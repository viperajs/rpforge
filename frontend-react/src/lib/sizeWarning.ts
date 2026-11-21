/** A build too big for one generation on its tier (2026-10-28): the server
 * refuses it before any hold with a 409 `too_large_to_build` (backend
 * build_size) — a Plan-off message by its words, a plan card's Generate by the
 * idea the planner's plan was written from — and the page shows why right
 * above the composer, with "Build anyway" when the server allows it
 * (`can_confirm`: never on the largest tier or when no tier fits, nor for a
 * day after a build of the account was cut off) and, when one fits, the
 * larger tier.
 *
 * A build that was cut off anyway (2026-11-21): the server refuses one that
 * asks for about as much again on a tier that writes no more (409
 * `cut_off_before`), and a turn that was cut off ends with an error event of
 * category `truncated`. Either way the page shows the advice above the
 * composer too, with one button: "Plan a smaller first version".
 * Pure, so it can be tested. */

export interface SizeWarning {
  /** The server's sentence: how many things, how many fit, what to do. */
  message: string;
  /** The smallest larger tier the request fits, if any. */
  biggerTier: string | null;
  /** Whether "Build anyway" is offered: the server's `can_confirm`. */
  canConfirm: boolean;
  /** What was refused: the warning holds only while these are unchanged. */
  text: string;
  tier: string;
  /** A Plan-off message (sent again through the composer) or a plan card's
   * Generate (run again on the same plan). */
  source: 'message' | 'plan';
}

/** The warning a refused build's 409 detail carries, or null for any other
 * refusal. A build with no text is a plan card's Generate. */
export function sizeWarningFrom(detail: unknown, text: string, tier: string): SizeWarning | null {
  if (!detail || typeof detail !== 'object') return null;
  const d = detail as Record<string, unknown>;
  if (d.error !== 'too_large_to_build' || typeof d.message !== 'string') return null;
  return {
    message: d.message,
    biggerTier: typeof d.bigger_tier === 'string' ? d.bigger_tier : null,
    canConfirm: d.can_confirm === true,
    text: text.trim(),
    tier,
    source: text.trim() ? 'message' : 'plan',
  };
}

/** Whether the warning still speaks about what would be built: on the same
 * tier in Generate mode, and for a message the same words sent Plan-off (an
 * edited request is checked again when it is sent). A new turn clears it. */
export function sizeWarningShown(w: SizeWarning | null,
  now: { text: string; tier: string; mode: string; planOn: boolean }): w is SizeWarning {
  if (!w || w.tier !== now.tier || now.mode !== 'build') return false;
  return w.source === 'plan' || (w.text === now.text.trim() && !now.planOn);
}

/** What "Plan a smaller first version" puts in the composer, with Plan on. */
export const SMALLER_PLAN_PROMPT = 'Plan a smaller first version of this: only the core. List what is left for later changes.';

/** The advice after a cut-off, shown above the composer. */
export interface CutOffAdvice {
  /** The server's sentence: what was cut off, and what to do instead. */
  message: string;
}

/** The advice a `cut_off_before` refusal carries, or null for any other. */
export function cutOffAdviceFrom(detail: unknown): CutOffAdvice | null {
  if (!detail || typeof detail !== 'object') return null;
  const d = detail as Record<string, unknown>;
  if (d.error !== 'cut_off_before' || typeof d.message !== 'string') return null;
  return { message: d.message };
}

/** Above the composer after a build turn that was cut off: the thread already
 * shows the server's whole message (what fits, which tier), so this one says
 * only where to go from here. */
export const CUT_OFF_TURN_ADVICE = 'That build was too big to write in one go, and nothing was charged. '
  + 'The planner can make a smaller first version for free; add the rest as changes after it.';

/** The advice after a build turn that was cut off at its tier's output budget:
 * its error event says category `truncated` (main._sse_response). */
export function cutOffAdviceFromTurn(event: { type?: unknown; category?: unknown } | null,
  action: string): CutOffAdvice | null {
  if (!event || event.type !== 'error' || event.category !== 'truncated' || action !== 'build') return null;
  return { message: CUT_OFF_TURN_ADVICE };
}

/** Shown in Generate mode, Plan on or off — a plan card's Generate is sent
 * with Plan on, and the button only has to fill the composer then. It goes
 * with the next turn, a click on the button, or another chat. */
export function cutOffAdviceShown(a: CutOffAdvice | null, now: { mode: string }): a is CutOffAdvice {
  return !!a && now.mode === 'build';
}

/** The composer's text after "Plan a smaller first version": the prompt, and
 * under it what the composer still holds — a refused message comes back to
 * it, and is what the planner is to make smaller. After a turn that ran, the
 * request is in the thread and the composer is empty. */
export function smallerPlanText(composerText: string): string {
  const held = composerText.trim();
  if (!held) return SMALLER_PLAN_PROMPT;
  return held.startsWith(SMALLER_PLAN_PROMPT) ? held : `${SMALLER_PLAN_PROMPT}\n\n${held}`;
}
