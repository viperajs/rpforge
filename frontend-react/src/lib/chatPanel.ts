/** The chat's result panel (2026-11 redesign): on a wide screen a delivered
 * resource opens beside the conversation instead of inside it, so the code
 * stays in view while the user keeps talking. The thread then carries one
 * short card per result (components/chat/ResultSummary.tsx) and the panel
 * shows the one picked, or the newest.
 * Pure: type imports only, so tests/chatPanel.test.mjs loads it in node. */
import type { ChatMessage } from './chat';

/** From this viewport width up there is room for the panel (42% of the page)
 * beside a thread that still fits the composer's controls on one row each:
 * 1440 − 240 for the history − 605 for the panel leaves the thread 595 px.
 * Below it a result stays in the thread, as before. */
export const PANEL_MIN_WIDTH = 1440;

/** A delivered resource: a build, a conversion or a fix, with its files. */
export function isResult(m: ChatMessage): boolean {
  return m.role === 'assistant' && m.kind !== 'plan' && m.kind !== 'error' && m.kind !== 'pending'
    && (m.files?.length ?? 0) > 0;
}

/** What a result is known by across a re-read of the thread: its generation.
 * The message's own id changes when the page's copy from the stream's done
 * event is replaced by the server's row. */
export function resultKey(m: ChatMessage): number {
  return m.generation_id ?? m.id;
}

/** The result the panel shows: the one the user picked while it is still in
 * the thread, else the newest. Null when the thread has no result. */
export function panelResult(messages: ChatMessage[], picked: number | null): ChatMessage | null {
  const results = messages.filter(isResult);
  if (!results.length) return null;
  return results.find((m) => resultKey(m) === picked) ?? results[results.length - 1];
}

/** The newest result's key, or null: when it changes, a new result arrived
 * and the panel follows it. */
export function newestResultKey(messages: ChatMessage[]): number | null {
  const shown = panelResult(messages, null);
  return shown ? resultKey(shown) : null;
}

export type ChecksTone = 'clean' | 'low' | 'high' | 'none';

/** One line about a result's automated checks for its short card: the worst
 * severities first, in the panel's own words. */
export function checksLine(m: ChatMessage): { tone: ChecksTone; text: string } {
  const counts = m.verification?.counts;
  if (!m.verification?.stages?.length || !counts) return { tone: 'none', text: '' };
  const parts = (['critical', 'high', 'medium', 'low'] as const)
    .filter((s) => (counts[s] ?? 0) > 0)
    .map((s) => `${counts[s]} ${s}`);
  if (!parts.length) return { tone: 'clean', text: 'No issues found' };
  return { tone: (counts.critical ?? 0) + (counts.high ?? 0) > 0 ? 'high' : 'low', text: parts.join(' · ') };
}

/** The short card's facts line: "5 files" for a build or conversion, "2 files
 * changed" for a fix. */
export function resultFacts(m: ChatMessage): string {
  if (m.kind === 'fix' && m.fix?.changes) {
    const n = m.fix.changes.length;
    return `${n} file${n === 1 ? '' : 's'} changed`;
  }
  const n = m.files?.length ?? 0;
  return `${n} file${n === 1 ? '' : 's'}`;
}
