/** The description written in the home page's prompt box, on its way into
 * ScriptForge's composer (components/home/Prompt.tsx → pages/ScriptForge.tsx).
 *
 * It travels in the router's location state, never in the URL: what a visitor
 * wrote must not reach analytics, the visit journeys or a shared link. A
 * reload keeps it (the browser restores history state), and it is gone with
 * the first turn, when the chat's own ?c= entry replaces this one.
 *
 * Pure, so tests/draft.test.mjs can run it. */
export interface Draft { text: string; framework?: string }

/** The most the prompt box hands over; the composer has its own, server-read cap. */
export const DRAFT_MAX_CHARS = 4000;

export function draftState(text: string, framework: string): { draft: Draft } {
  const trimmed = text.trim().slice(0, DRAFT_MAX_CHARS);
  return { draft: { text: trimmed, framework } };
}

/** The draft in a location's state, or null: state is whatever a history entry
 * holds, so every field is checked. */
export function draftFrom(state: unknown): Draft | null {
  if (!state || typeof state !== 'object') return null;
  const draft = (state as { draft?: unknown }).draft;
  if (!draft || typeof draft !== 'object') return null;
  const { text, framework } = draft as { text?: unknown; framework?: unknown };
  if (typeof text !== 'string') return null;
  return {
    text: text.slice(0, DRAFT_MAX_CHARS),
    ...(typeof framework === 'string' ? { framework } : {}),
  };
}
