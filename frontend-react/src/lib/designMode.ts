/** Design mode (2026-10-26), the pure half: the 1920 × 1080 page fitted
 * into the canvas, where the picked element's pin and its input sit over the
 * scaled frame, the pick itself (one element at a time), the edit request,
 * and what the page is sent once it has loaded. components/chat/DesignMode.tsx
 * draws it; the frame and its runtime are lib/nuiPreview.ts. Pure —
 * tests/designMode.test.mjs loads it straight in node. */

import { PREVIEW_HEIGHT, PREVIEW_WIDTH, type PickedElement, type PreviewRect } from './nuiPreview.ts';

/** Characters of instructions in one edit, the pins' and the chat's together
 * (backend model_tiers.UI_EDIT_INSTRUCTIONS_MAX_CHARS). */
export const INSTRUCTIONS_MAX = 4000;
export const INSTRUCTION_MIN = 3;

const PIN_RADIUS = 12;
const EDGE = 8;

// ─── the canvas ──────────────────────────────────────────────────────────────

/** Where the scaled page sits in the canvas: its scale and its box. */
export interface FrameFit { scale: number; left: number; top: number; width: number; height: number }

/** The PREVIEW_WIDTH × PREVIEW_HEIGHT page fitted into a `width` × `height`
 * canvas with `pad` around it: the aspect kept, centred. */
export function fitFrame(width: number, height: number, pad = 24): FrameFit {
  const w = Math.max(0, width - 2 * pad);
  const h = Math.max(0, height - 2 * pad);
  const scale = w > 0 && h > 0 ? Math.min(w / PREVIEW_WIDTH, h / PREVIEW_HEIGHT) : 0;
  const fw = PREVIEW_WIDTH * scale;
  const fh = PREVIEW_HEIGHT * scale;
  return { scale, left: (width - fw) / 2, top: (height - fh) / 2, width: fw, height: fh };
}

/** A rect the frame reported (page px) → canvas px. */
export function toCanvas(rect: PreviewRect, fit: FrameFit): PreviewRect {
  return { x: fit.left + rect.x * fit.scale, y: fit.top + rect.y * fit.scale, w: rect.w * fit.scale, h: rect.h * fit.scale };
}

const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), Math.max(lo, hi));

/** A pin's centre: the element's top-left corner in the canvas, kept on the page. */
export function pinPoint(rect: PreviewRect, fit: FrameFit): { x: number; y: number } {
  const r = toCanvas(rect, fit);
  return {
    x: clamp(r.x, fit.left + PIN_RADIUS, fit.left + fit.width - PIN_RADIUS),
    y: clamp(r.y, fit.top + PIN_RADIUS, fit.top + fit.height - PIN_RADIUS),
  };
}

/** The inline input next to a pin: to its right, else to its left, never off the canvas. */
export function inputBox(pin: { x: number; y: number }, canvasW: number, canvasH: number, w = 300, h = 104) {
  let left = pin.x + PIN_RADIUS + 8;
  if (left + w > canvasW - EDGE) left = pin.x - PIN_RADIUS - 8 - w;
  return { left: clamp(left, EDGE, canvasW - w - EDGE), top: clamp(pin.y - PIN_RADIUS, EDGE, canvasH - h - EDGE), width: w };
}

// ─── the picked element ──────────────────────────────────────────────────────

export type PinStatus = 'ready' | 'working';

export interface Pin {
  /** Stable while the pin lives; its number is its place in the list. */
  id: string;
  element: PickedElement;
  /** Where the frame last saw the element (page px), null when it is gone. */
  rect: PreviewRect | null;
  note: string;
  status: PinStatus;
}

export interface DesignState {
  picking: boolean;
  developerOpen: boolean;
  chatOpen: boolean;
  redesignOpen: boolean;
  pins: Pin[];
  /** The pin whose input is open. */
  activePin: string | null;
  seq: number;
}

export const initialDesign = (): DesignState => ({
  picking: false, developerOpen: false, chatOpen: true, redesignOpen: false, pins: [], activePin: null, seq: 0,
});

export type DesignAction =
  | { type: 'picking'; on: boolean }
  | { type: 'developer'; open?: boolean }
  | { type: 'chat'; open?: boolean }
  | { type: 'redesign'; open: boolean }
  | { type: 'pick'; element: PickedElement; rect: PreviewRect | null }
  | { type: 'note'; id: string; note: string }
  | { type: 'activate'; id: string | null }
  | { type: 'remove'; id: string }
  | { type: 'rects'; rects: Record<string, PreviewRect | null> }
  | { type: 'sending' }
  | { type: 'sent' }
  | { type: 'failed' };

const working = (s: DesignState) => s.pins.some((p) => p.status === 'working');

export function designReducer(s: DesignState, a: DesignAction): DesignState {
  switch (a.type) {
    case 'picking':
      return working(s) && a.on ? s : { ...s, picking: a.on };
    case 'developer':
      return { ...s, developerOpen: a.open ?? !s.developerOpen };
    case 'chat':
      return { ...s, chatOpen: a.open ?? !s.chatOpen };
    case 'redesign':
      return { ...s, redesignOpen: a.open };
    case 'pick': {
      if (working(s)) return s;
      // One element at a time: clicking another moves the pin there, and
      // the words written so far go with it.
      const current = s.pins[0];
      if (current && current.element.selector === a.element.selector) {
        return { ...s, activePin: current.id, pins: [{ ...current, rect: a.rect ?? current.rect }] };
      }
      const id = `pin-${s.seq + 1}`;
      return { ...s, seq: s.seq + 1, activePin: id,
        pins: [{ id, element: a.element, rect: a.rect, note: current?.note ?? '', status: 'ready' }] };
    }
    case 'note':
      return { ...s, pins: s.pins.map((p) => (p.id === a.id && p.status !== 'working' ? { ...p, note: a.note } : p)) };
    case 'activate':
      return { ...s, activePin: a.id };
    case 'remove':
      if (working(s)) return s;
      return { ...s, pins: s.pins.filter((p) => p.id !== a.id), activePin: s.activePin === a.id ? null : s.activePin };
    case 'rects':
      return { ...s, pins: s.pins.map((p) => (p.id in a.rects ? { ...p, rect: a.rects[p.id] } : p)) };
    case 'sending':
      return { ...s, picking: false, activePin: null, redesignOpen: false,
        pins: s.pins.map((p) => ({ ...p, status: 'working' })) };
    case 'sent':
      return { ...s, pins: [], activePin: null };
    case 'failed':
      return { ...s, pins: s.pins.map((p) => ({ ...p, status: 'ready' })) };
    default:
      return s;
  }
}

/** "button · 'Buy'" — the picked element as the chat names it ("1 · button ·
 * 'Buy'" with a number, for a request that carries several). */
export function pinChip(el: Pick<PickedElement, 'tag' | 'text'>, n?: number): string {
  const text = el.text.length > 28 ? `${el.text.slice(0, 27)}…` : el.text;
  const name = text ? `${el.tag} · '${text}'` : el.tag;
  return n === undefined ? name : `${n} · ${name}`;
}

export type SendCheck = { ok: true } | { ok: false; reason: string };

/** Whether the pins and the chat's words make an edit — or what is missing.
 * A pin without words of its own takes the chat's. */
/** The server's caps on an edit's words (GET /limits ui_instruction_chars,
 * ui_instructions_chars; backend abuse_config), counted as it counts them. */
export interface InstructionCaps { each: number; total: number }
export const INSTRUCTION_EACH_MAX = 2000;

export function sendCheck(pins: Pin[], chatText: string,
  caps: InstructionCaps = { each: INSTRUCTION_EACH_MAX, total: INSTRUCTIONS_MAX }): SendCheck {
  if (!pins.length) return { ok: false, reason: 'Click the part of the page to change.' };
  if (pins.some((p) => p.status === 'working')) return { ok: false, reason: 'An edit is running.' };
  const general = chatText.trim().length >= INSTRUCTION_MIN;
  const silent = pins.findIndex((p) => p.note.trim().length < INSTRUCTION_MIN);
  if (silent !== -1 && !general) {
    return { ok: false, reason: pins.length === 1 ? 'Describe the change.' : `Describe the change for pin ${silent + 1}.` };
  }
  const count = (text: string) => Array.from(text.trim()).length;
  if ([chatText, ...pins.map((p) => p.note)].some((t) => count(t) > caps.each)) {
    return { ok: false, reason: `Keep each instruction under ${caps.each.toLocaleString('en-US')} characters.` };
  }
  const total = count(chatText) + pins.reduce((n, p) => n + count(p.note), 0);
  if (total > caps.total) {
    return { ok: false, reason: `Keep the instructions under ${caps.total.toLocaleString('en-US')} characters in all.` };
  }
  return { ok: true };
}

export interface EditBody {
  pins: { element: PickedElement; instruction: string }[];
  instruction: string;
  base_version: number;
  expected_credits: number;
}

/** The edit request (POST /generations/{id}/ui/edit). Design mode sends one
 * element; the API takes up to 5 pins in the same one call, one version and
 * one price — a free edit, else one credit. */
export function editRequest(pins: Pin[], chatText: string, baseVersion: number, price: number): EditBody {
  return {
    pins: pins.map((p) => ({ element: p.element, instruction: p.note.trim() })),
    instruction: chatText.trim(),
    base_version: baseVersion,
    expected_credits: price,
  };
}

/** The send button: what it sends and what that costs. */
export function editLabel(price: number, freeLeft: number, count = 1): string {
  const what = count > 1 ? `Edit ${count} elements` : 'Edit element';
  return price === 0 ? `${what} · Free (${freeLeft} left)` : `${what} · ${price} credit${price === 1 ? '' : 's'}`;
}

/** The toolbar's badge. */
export function freeEditsBadge(freeLeft: number, price: number): string {
  return freeLeft > 0 ? `Element edits: ${freeLeft} free left` : `Element edits: ${price} credit${price === 1 ? '' : 's'} each`;
}

/** "Changed: the close button is red; the title is bigger." — from the
 * fixer-style summary lines ("html/style.css: the close button is red."). */
export function changedText(summary: string[]): string {
  const lines = summary.map((l) => l.replace(/^[\w./-]+\.(?:html?|css|js|json|lua):\s*/i, '').replace(/\.\s*$/, '').trim())
    .filter(Boolean);
  return lines.length ? `Changed: ${lines.join('; ')}.` : 'Changed the page.';
}

// ─── "Try another look" (design variety, 2026-12-11) ─────────────────────────

/** A kit page's look as GET /generations/{id}/ui gives it (backend ui_kit.Look). */
export interface PageLook {
  theme: string;
  variants: Record<string, string>;
  accent: string | null;
  speedo: string | null;
  /** "PAPER, RED accent · LIST + DETAIL" */
  label: string;
}

/** Whether the toolbar offers "Try another look": only a page on the UI kit
 * (`look`), and one a new design can work on (`redesign` not null). */
export function anotherLookShown(info: { look?: PageLook | null; redesign?: 'redesign' | 'restyle' | null } | null | undefined): boolean {
  return !!info?.look && !!info.redesign;
}

/** The button: what it does and what it costs (UI_REDESIGN_CREDITS). */
export function anotherLookLabel(price: number): string {
  return `Try another look · ${price} credit${price === 1 ? '' : 's'}`;
}

/** The button's tooltip: what changes. A UI too big to write out again
 * (`restyle`) changes its colours only. */
export function anotherLookTitle(look: PageLook | null | undefined, mode: 'redesign' | 'restyle' | null | undefined): string {
  const now = look ? ` Now: ${look.label}.` : '';
  return mode === 'restyle'
    ? `Another theme and accent of the UI kit. This UI is too big to rearrange, so its layout stays.${now}`
    : `Another theme and layout of the UI kit, one this UI hasn't had. The Lua stays as it is.${now}`;
}

/** The request: the redesign endpoint with `another_look`, at the price the button showed. */
export function anotherLookRequest(baseVersion: number, price: number, note = '') {
  return { note: note.trim(), base_version: baseVersion, expected_credits: price, another_look: true as const };
}

/** A version's name in the versions list: "Another look: PAPER · LIST +
 * DETAIL" for one (its instruction's first line), else what kind it is. */
export function versionName(v: { kind: 'original' | 'ui_edit' | 'ui_redesign'; instruction?: string | null }): string {
  const first = (v.instruction ?? '').split('\n')[0].trim();
  if (v.kind === 'ui_redesign' && first.startsWith('Another look:')) return first;
  return { original: 'Generated', ui_edit: 'Element edit', ui_redesign: 'New design' }[v.kind];
}

// ─── closing, and a script that moved on the server ──────────────────────────

/** Whether closing Design mode leaves a running job: only before its commit
 * point, when leaving cancels it and nothing is charged. Past it the job
 * finishes on the server, so its answer is still read for the files card. */
export function abortOnClose(job: { checking: boolean } | null): boolean {
  return !!job && !job.checking;
}

/** Whether the server's `version` is not the one on screen and has to be
 * fetched: a job left running, another tab, a history copy from before an
 * edit. A job of this page's own brings its version itself. */
export function newerOnServer(version: number, shown: number, running: boolean): boolean {
  return !running && version !== shown;
}

// ─── the page on load ────────────────────────────────────────────────────────

export interface LoadEvent {
  opens: boolean;
  payload: Record<string, unknown>;
  /** Absent from a backend from before 2026-11-23 (lib/uiEdit.ts UiEvent). */
  role?: 'state' | 'screen' | 'close';
  key?: string | null;
  value?: string | null;
}
export interface LoadScreen { label: string; events: number[] }
export interface LoadInfo { events: LoadEvent[]; screens?: LoadScreen[] }
export type LoadMessage = { rpforge: 'event'; payload: Record<string, unknown>; index?: number } | { rpforge: 'reveal' };

/** What the page is sent once it has loaded, for a backend from before
 * 2026-11-23 (no roles): nothing when it has its own browser preview (it
 * opens itself, with its own sample data); else the first event the Lua opens
 * the UI with — or, when the Lua sends none we could read, a reveal, so the
 * screen is never empty. */
export function onLoadMessages(events: LoadEvent[] | null | undefined, ownPreview = false): LoadMessage[] {
  if (ownPreview) return [];
  const opener = (events || []).find((e) => e.opens);
  return opener ? [{ rpforge: 'event', payload: opener.payload }] : [{ rpforge: 'reveal' }];
}

/** What Design mode shows (the toolbar's Screen control): 'auto' (the
 * default), 'game' (only what the Lua sends by itself — a HUD), 'own' (the
 * page's own browser preview), or a screen by its label. */
export type ViewPick = 'auto' | 'game' | 'own' | `screen:${string}`;

/** One step of showing the page. `fresh`: a new frame, run `mode` ('own' —
 * the page's own preview; 'game' — as in the game), and `send` is all it is
 * sent; else `send` goes on top of what the frame already shows. `check`:
 * ask the frame whether anything shows, and on nothing go to the next step. */
export interface PlayStep {
  mode: 'game' | 'own';
  fresh: boolean;
  send: LoadMessage[];
  check: boolean;
  hint?: string;
}

export const HINT_NOTHING_OPENS = 'Nothing the Lua sends shows this page, so its hidden parts are shown as they load. '
  + '… → Developer tools tries its messages.';
export const HINT_HIDDEN = 'The page showed nothing, so its hidden parts are shown as they load.';
export const HINT_IN_GAME = 'In the game nothing shows until the Lua opens a screen. Pick one under Screen.';

const hasRoles = (info: LoadInfo | null | undefined) => !!info && info.events.some((e) => typeof e.role === 'string');

const eventMessage = (e: LoadEvent, index: number): LoadMessage => ({ rpforge: 'event', payload: e.payload, index });

function stateMessages(info: LoadInfo): LoadMessage[] {
  return info.events.flatMap((e, i) => (e.role === 'state' ? [eventMessage(e, i)] : []));
}

function screenMessages(info: LoadInfo, screen: LoadScreen): LoadMessage[] {
  return screen.events.filter((i) => i >= 0 && i < info.events.length && info.events[i].role !== 'close')
    .map((i) => eventMessage(info.events[i], i));
}

/** The views the Screen control lists, in its order. */
export function viewOptions(info: LoadInfo | null | undefined, ownPreview: boolean): { value: ViewPick; label: string }[] {
  const out: { value: ViewPick; label: string }[] = [{ value: 'auto', label: 'Auto' }];
  if (hasRoles(info) && stateMessages(info!).length) out.push({ value: 'game', label: 'In game' });
  for (const s of (hasRoles(info) && info!.screens) || []) out.push({ value: `screen:${s.label}`, label: s.label });
  if (ownPreview) out.push({ value: 'own', label: "Page's own preview" });
  return out;
}

/** The pick to show: `pick` while the page still offers it (a version can
 * drop a screen), else Auto. */
export function settleView(pick: ViewPick, info: LoadInfo | null | undefined, ownPreview: boolean): ViewPick {
  return viewOptions(info, ownPreview).some((o) => o.value === pick) ? pick : 'auto';
}

/** How the page is shown for a view, step by step.
 *
 * Auto: (1) in game — the state messages, when the Lua sends any (a HUD
 * opens on the HUD); (2) if nothing shows, the page's own preview when it has
 * one (a phone); (3) else the first screen on top of the state (a shop, an
 * MDT, a minigame); (4) else the hidden parts, revealed. A screen: the state,
 * then its messages — the settings open over the HUD, as in the game. A
 * backend from before (no roles): today's single opener (onLoadMessages). */
export function loadPlan(info: LoadInfo | null | undefined, ownPreview: boolean, pick: ViewPick = 'auto'): PlayStep[] {
  const reveal: LoadMessage = { rpforge: 'reveal' };
  if (!hasRoles(info)) {
    const first = onLoadMessages(info?.events, ownPreview);
    if (ownPreview) {
      return [{ mode: 'own', fresh: true, send: [], check: true },
        { mode: 'own', fresh: false, send: [reveal], check: false, hint: HINT_HIDDEN }];
    }
    if (first[0]?.rpforge === 'event') {
      return [{ mode: 'game', fresh: true, send: first, check: true },
        { mode: 'game', fresh: false, send: [reveal], check: false, hint: HINT_HIDDEN }];
    }
    return [{ mode: 'game', fresh: true, send: [reveal], check: false, hint: HINT_NOTHING_OPENS }];
  }
  const data = info!;
  const state = stateMessages(data);
  const screens = data.screens || [];
  const view = settleView(pick, data, ownPreview);
  if (view === 'own') {
    return [{ mode: 'own', fresh: true, send: [], check: true },
      { mode: 'own', fresh: false, send: [reveal], check: false, hint: HINT_HIDDEN }];
  }
  if (view === 'game') {
    return [{ mode: 'game', fresh: true, send: state, check: true },
      { mode: 'game', fresh: false, send: [], check: false, hint: HINT_IN_GAME }];
  }
  if (view.startsWith('screen:')) {
    const screen = screens.find((s) => `screen:${s.label}` === view)!;
    return [{ mode: 'game', fresh: true, send: [...state, ...screenMessages(data, screen)], check: true },
      { mode: 'game', fresh: false, send: [reveal], check: false, hint: HINT_HIDDEN }];
  }
  const steps: PlayStep[] = [];
  if (state.length) steps.push({ mode: 'game', fresh: true, send: state, check: true });
  if (ownPreview) steps.push({ mode: 'own', fresh: true, send: [], check: true });
  if (screens.length) {
    const first = screenMessages(data, screens[0]);
    const onTop = steps.length > 0 && steps[steps.length - 1].mode === 'game';
    steps.push(onTop ? { mode: 'game', fresh: false, send: first, check: true }
      : { mode: 'game', fresh: true, send: [...state, ...first], check: true });
  }
  const last = steps[steps.length - 1];
  steps.push(last ? { mode: last.mode, fresh: false, send: [reveal], check: false, hint: HINT_HIDDEN }
    : { mode: 'game', fresh: true, send: [reveal], check: false, hint: HINT_NOTHING_OPENS });
  return steps;
}

/** The step after `step` once the frame says nothing shows: its index, or
 * null when this was the last. */
export function nextStep(plan: PlayStep[], step: number): number | null {
  return step + 1 < plan.length ? step + 1 : null;
}
