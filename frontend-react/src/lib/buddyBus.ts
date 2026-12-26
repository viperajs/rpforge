import { useSyncExternalStore } from 'react';
import { trackEvent } from './presence.ts';

// What the rest of the site tells Forge, the helper in the corner
// (components/buddy/ForgeBuddy.tsx, loaded on its own after the page): the
// chat's run as the server reports it, how the run ended, a short message in
// the composer, and whether the visitor hid the helper. Small on purpose —
// ScriptForge, the composer, the navbar and the footer import it, and the
// helper itself is a separate download. Pure apart from the store; node's
// test runner covers it (tests/forgeBuddy.test.mjs).

export type BuddyRunKind = 'plan' | 'build' | 'convert' | 'fix';

/** A chat run while it streams, as the server reports it: file_start events
 * (`files`, the newest `file`) and the commit point (`written`: the code is
 * written and the checks run). */
export interface BuddyRun {
  kind: BuddyRunKind;
  written: boolean;
  files: number;
  file: string | null;
}

/** How a run ended, read off its done or error event (outcomeOf). */
export interface BuddyOutcome {
  result: 'done' | 'questions' | 'failed' | 'stopped';
  kind: BuddyRunKind;
  /** What the run held: a failed paid run gives it back (main._sse_response
   * refunds every failure). Null when the page doesn't know it. */
  credits: number | null;
  /** A script whose install steps are its README's own, not the helper's
   * FiveM ones (a resource for another game, lib/platform.ts). */
  ownSteps?: true;
}

export type BuddyMessage =
  | { type: 'run'; run: BuddyRun | null }
  | { type: 'outcome'; outcome: BuddyOutcome }
  | { type: 'nudge' };

/** The fixed labels the admin panel counts (backend admin_metrics.BUDDY_EVENTS). */
export const BUDDY_EVENTS = {
  opened: 'Forge Buddy: tips opened',
  tip: 'Forge Buddy: tip viewed',
  hidden: 'Forge Buddy: hidden',
  shown: 'Forge Buddy: shown again',
} as const;

const HIDDEN_KEY = 'rpforge_buddy_hidden';

const listeners = new Set<(m: BuddyMessage) => void>();
let lastRun: BuddyRun | null = null;
let nudged = false;

/** The helper listens here. It gets the run in flight at once, so a helper
 * that loads mid-run still shows it. */
export function onBuddy(fn: (m: BuddyMessage) => void): () => void {
  listeners.add(fn);
  if (lastRun) fn({ type: 'run', run: lastRun });
  return () => { listeners.delete(fn); };
}

const emit = (m: BuddyMessage) => { for (const fn of [...listeners]) fn(m); };

/** The chat's run on screen, or null when none is shown. */
export function reportRun(run: BuddyRun | null): void {
  const same = run && lastRun && run.kind === lastRun.kind && run.written === lastRun.written
    && run.files === lastRun.files && run.file === lastRun.file;
  if (same || (!run && !lastRun)) return;
  lastRun = run;
  emit({ type: 'run', run });
}

export function reportOutcome(outcome: BuddyOutcome | null): void {
  if (!outcome) return;
  lastRun = null;
  emit({ type: 'outcome', outcome });
}

/** The events a chat turn can end with (lib/api SSEEvent), as much as this reads. */
interface EndEvent { type: string; category?: unknown; chat_message?: { kind?: unknown } | null }

/** How a turn ended, or null when the page has no end event for it (a turn
 * refused before its stream opened — nothing was held — or a stream that
 * broke off: the thread says what happened). A paid run's error event comes
 * after its hold was given back (main._sse_response: "No credit was
 * charged."); a plan is free; Stop, and a run cancelled before its code was
 * written, end with category "cancelled", refunded too. */
export function outcomeOf(kind: BuddyRunKind, ended: EndEvent | null, credits: number | null,
  ownSteps = false): BuddyOutcome | null {
  if (!ended) return null;
  if (ended.type === 'done') {
    return { result: ended.chat_message?.kind === 'questions' ? 'questions' : 'done', kind, credits,
      ...(ownSteps ? { ownSteps: true } : {}) };
  }
  if (ended.type !== 'error') return null;
  return { result: ended.category === 'cancelled' ? 'stopped' : 'failed', kind, credits };
}

/** The words a Plan-off description is read as (backend first_build.word_count). */
export function wordCount(text: string): number {
  return (text.match(/[\p{L}\p{N}]+(?:['’-][\p{L}\p{N}]+)*|\/[\p{L}\p{N}_]+/gu) ?? []).length;
}

/** Under this, a description says too little (backend first_build.SHORT_WORDS). */
export const SHORT_WORDS = 20;

/** Whether pointing at Build with `text` in the composer earns the tip about
 * detail: Generate mode, something typed, under SHORT_WORDS words. */
export function shouldNudge(text: string, mode: string): boolean {
  const n = wordCount(text);
  return mode === 'build' && n > 0 && n < SHORT_WORDS;
}

/** The composer's Build button got the pointer or the focus: one tip about
 * detail, once per page load. */
export function nudgeBuild(text: string, mode: string): void {
  if (nudged || !shouldNudge(text, mode) || listeners.size === 0) return;
  nudged = true;
  emit({ type: 'nudge' });
}

// Hidden: remembered per browser. Storage can be blocked (a private window,
// a strict setting): the helper then shows, and hiding lasts for the page.
const hiddenListeners = new Set<() => void>();
let hiddenNow: boolean | null = null;

export function readHidden(storage: Pick<Storage, 'getItem'> | null): boolean {
  try { return storage?.getItem(HIDDEN_KEY) === '1'; } catch { return false; }
}

export function writeHidden(storage: Pick<Storage, 'setItem' | 'removeItem'> | null, hidden: boolean): void {
  try {
    if (hidden) storage?.setItem(HIDDEN_KEY, '1'); else storage?.removeItem(HIDDEN_KEY);
  } catch { /* blocked storage: it lasts for this page */ }
}

const local = (): Storage | null => {
  try { return typeof window === 'undefined' ? null : window.localStorage; } catch { return null; }
};

export function buddyHidden(): boolean {
  if (hiddenNow === null) hiddenNow = readHidden(local());
  return hiddenNow;
}

/** "Hide helper" in its panel, and the way back in the footer and the
 * account menu. */
export function setBuddyHidden(hidden: boolean): void {
  if (buddyHidden() === hidden) return;
  hiddenNow = hidden;
  writeHidden(local(), hidden);
  trackEvent('action', hidden ? BUDDY_EVENTS.hidden : BUDDY_EVENTS.shown);
  for (const fn of [...hiddenListeners]) fn();
}

const subscribeHidden = (fn: () => void) => { hiddenListeners.add(fn); return () => { hiddenListeners.delete(fn); }; };

/** Whether the visitor hid the helper. False on the server (the prerender
 * draws nothing of the helper either way). */
export function useBuddyHidden(): boolean {
  return useSyncExternalStore(subscribeHidden, buddyHidden, () => false);
}

/** Pages the helper stays off: the admin panel and the one-task pages a link
 * in an email opens. */
const OFF_PATHS = ['/admin', '/reset-password', '/verify-email', '/email-updates', '/feedback', '/pay-crypto'];

export function buddyAllowed(pathname: string): boolean {
  return !OFF_PATHS.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}
