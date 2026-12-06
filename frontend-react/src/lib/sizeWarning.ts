/** A build too big for one generation on its tier.
 *
 * It is never run as one (2026-11-30: 17 of 29 real-user failures were builds
 * cut off at their output budget, each paid in full and delivered to nobody).
 * The server refuses it before any hold with a 409 — `too_large_to_build` by
 * its size (backend build_size: a Plan-off message by its words, a plan
 * card's Generate by the idea the planner's plan was written from), or
 * `cut_off_before` because a build like it was just cut off — and a build
 * that was cut off anyway ends with an error event of category `truncated`.
 * All three carry the same offer, and the page shows it right above the
 * composer:
 *
 *   in parts              written file by file, at a price by its size
 *   a core first version  one generation at the tier's own price, the rest
 *                         added as changes
 *
 * plus the larger tier when it fits one generation there, and the planner's
 * free smaller first version. Until then the warning had "Build anyway" — one
 * generation, sent past it. Pure, so it can be tested. */

/** What the server offers instead of one generation. */
export interface SplitOffer {
  /** Built in parts: its price in credits and about how many lines that pays for. */
  parts: { credits: number; lines: number | null } | null;
  /** A core first version, at the tier's own price. An update has none. */
  core: { credits: number } | null;
}

export interface SizeWarning {
  /** The server's sentence: why it is not one generation, and what it can be. */
  message: string;
  /** The smallest larger tier that writes it in one generation, if any. */
  biggerTier: string | null;
  offer: SplitOffer;
  /** What was refused: the warning holds only while these are unchanged. */
  text: string;
  tier: string;
  /** A Plan-off message the composer still holds (sent again through it), a
   * plan card's Generate (run again on the same plan), a build turn that
   * ran and was cut off (its spec is the thread's latest plan), or a
   * conversion past the lines its tier's price covers (the composer still
   * holds the code; 2026-12-06). */
  source: 'message' | 'plan' | 'turn' | 'convert';
  /** convert: a whole resource, converted file by file. */
  inParts?: boolean;
}

export type SplitKind = 'parts' | 'core';

function credits(value: unknown): number | null {
  return typeof value === 'number' && Number.isInteger(value) && value > 0 ? value : null;
}

/** The offer in a refusal's detail or a cut-off turn's error event. A server
 * that says nothing offers nothing. */
export function offerFrom(source: unknown): SplitOffer {
  const offer = source && typeof source === 'object' ? (source as Record<string, unknown>).offer : null;
  const o = offer && typeof offer === 'object' ? offer as Record<string, unknown> : {};
  const parts = o.parts && typeof o.parts === 'object' ? o.parts as Record<string, unknown> : null;
  const core = o.core && typeof o.core === 'object' ? o.core as Record<string, unknown> : null;
  const partsCredits = parts ? credits(parts.credits) : null;
  const coreCredits = core ? credits(core.credits) : null;
  return {
    parts: partsCredits === null ? null : { credits: partsCredits, lines: credits(parts?.lines) },
    core: coreCredits === null ? null : { credits: coreCredits },
  };
}

/** The warning a refused build's 409 detail carries, or null for any other
 * refusal. A build with no text is a plan card's Generate. */
export function sizeWarningFrom(detail: unknown, text: string, tier: string): SizeWarning | null {
  if (!detail || typeof detail !== 'object') return null;
  const d = detail as Record<string, unknown>;
  if ((d.error !== 'too_large_to_build' && d.error !== 'cut_off_before') || typeof d.message !== 'string') return null;
  return {
    message: d.message,
    biggerTier: typeof d.bigger_tier === 'string' ? d.bigger_tier : null,
    offer: offerFrom(d),
    text: text.trim(),
    tier,
    source: text.trim() ? 'message' : 'plan',
  };
}

/** The price a conversion past the lines its tier's price covers is quoted
 * at (409 too_large_to_convert, backend main._too_large_to_convert): the user
 * confirms it before anything runs — the button sends the conversion again
 * with confirm_large at that price. Null for any other refusal. */
export function convertWarningFrom(detail: unknown, tier: string): SizeWarning | null {
  if (!detail || typeof detail !== 'object') return null;
  const d = detail as Record<string, unknown>;
  if (d.error !== 'too_large_to_convert' || typeof d.message !== 'string') return null;
  const offer = offerFrom(d);
  if (!offer.parts) return null;
  return { message: d.message, biggerTier: null, offer: { parts: offer.parts, core: null }, text: '', tier,
    source: 'convert', inParts: d.in_parts === true };
}

/** The confirm button of a conversion's quote. */
export function convertConfirmLabel(price: number, inParts: boolean, upTo = false): string {
  return `${inParts ? 'Convert in parts' : 'Convert'} · ${upTo ? 'up to ' : ''}${creditsText(price)}`;
}

/** Above the composer after a build turn that was cut off: the thread already
 * shows the server's whole message, so this one says only where to go from here. */
export const CUT_OFF_TURN_ADVICE = 'That build was too big to write in one go, and nothing was charged.';

/** The warning after a build turn that was cut off at its tier's output
 * budget: its error event says category `truncated` (main._sse_response) and
 * carries the offer. Its spec is in the thread, so the composer is empty. */
export function sizeWarningFromTurn(event: { type?: unknown; category?: unknown } | null,
  action: string, tier: string): SizeWarning | null {
  if (!event || event.type !== 'error' || event.category !== 'truncated' || action !== 'build') return null;
  const e = event as Record<string, unknown>;
  return {
    message: CUT_OFF_TURN_ADVICE,
    biggerTier: typeof e.bigger_tier === 'string' ? e.bigger_tier : null,
    offer: offerFrom(e),
    text: '',
    tier,
    source: 'turn',
  };
}

/** Whether the warning still speaks about what would be built: on the same
 * tier in Generate mode, and for a message the same words sent Plan-off (an
 * edited request is checked again when it is sent). A new turn clears it. */
export function sizeWarningShown(w: SizeWarning | null,
  now: { text: string; tier: string; mode: string; planOn: boolean }): w is SizeWarning {
  if (w?.source === 'convert') return now.mode === 'convert';
  if (!w || w.tier !== now.tier || now.mode !== 'build') return false;
  return w.source !== 'message' || (w.text === now.text.trim() && !now.planOn);
}

/** What a way of the offer costs, or null when the server does not offer it. */
export function splitCredits(w: SizeWarning | null, kind: SplitKind): number | null {
  return (kind === 'parts' ? w?.offer.parts?.credits : w?.offer.core?.credits) ?? null;
}

/** What a build sent as one way of the offer carries: the flag the server
 * reads and the price the button showed (it refuses any other). */
export function splitTurn(kind: SplitKind, price: number): { confirm_large?: true; core?: true; expected_credits: number } {
  return kind === 'parts' ? { confirm_large: true, expected_credits: price } : { core: true, expected_credits: price };
}

function creditsText(n: number): string {
  return `${n} credit${n === 1 ? '' : 's'}`;
}

/** A button of the offer, with its price. `upTo`: a build in parts on credits
 * v2 is charged by what it really used, the price being the most it can cost. */
export function splitLabel(kind: SplitKind, price: number, upTo = false): string {
  return kind === 'parts' ? `Build in parts · ${upTo ? 'up to ' : ''}${creditsText(price)}` : `Core first version · ${creditsText(price)}`;
}

/** What a delivered build says above its files when it was a core first
 * version, or a build in parts that left something out: what is still to
 * add, so "add the rest as changes" has a list to work from. Null for an
 * ordinary build, and for a build in parts that left nothing out. */
export function builtAsNote(m: { core?: boolean; parts?: number; left_out?: string }): string | null {
  const left = (m.left_out ?? '').trim().replace(/[.\s]+$/, '');
  if (m.core) {
    return left ? `This is the core first version. Left for later: ${left}. Ask for them as changes, one at a time.`
      : 'This is the core first version. Add the rest as changes, one at a time.';
  }
  return m.parts && left ? `Built in ${m.parts} parts. Left for later: ${left}. Ask for them as changes, one at a time.`
    : null;
}

/** Whether "Plan a smaller first version" is offered: where a first version
 * is — a first build. An update is offered no core version, and has no first
 * version to plan either: its ways out are in parts, a larger tier, or a
 * smaller change. */
export function planSmallerOffered(warning: SizeWarning | null): boolean {
  return warning?.offer.core != null;
}

/** What "Plan a smaller first version" puts in the composer, with Plan on. */
export const SMALLER_PLAN_PROMPT = 'Plan a smaller first version of this: only the core. List what is left for later changes.';

/** The composer's text after "Plan a smaller first version": the prompt, and
 * under it what the composer still holds — a refused message comes back to
 * it, and is what the planner is to make smaller. After a turn that ran, the
 * request is in the thread and the composer is empty. */
export function smallerPlanText(composerText: string): string {
  const held = composerText.trim();
  if (!held) return SMALLER_PLAN_PROMPT;
  return held.startsWith(SMALLER_PLAN_PROMPT) ? held : `${SMALLER_PLAN_PROMPT}\n\n${held}`;
}
