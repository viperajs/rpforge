/** A build too big for one generation on its tier (2026-10-28): the server
 * refuses it before any hold with a 409 `too_large_to_build` (backend
 * build_size) — a Plan-off message by its words, a plan card's Generate by the
 * idea the planner's plan was written from — and the page shows why right
 * above the composer, with "Build anyway" and, when one fits, the larger tier.
 * Pure, so it can be tested. */

export interface SizeWarning {
  /** The server's sentence: how many things, how many fit, what to do. */
  message: string;
  /** The smallest larger tier the request fits, if any. */
  biggerTier: string | null;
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
