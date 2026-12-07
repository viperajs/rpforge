/** Size quotes (backend size_quote.py, 2026-12-07).
 *
 * A turn that takes the user's own files — a conversion, a fix, a build sent
 * with screenshots — is priced by its size before it runs: the server counts
 * the request's tokens and answers with the files, the lines and the credits.
 * Credits only: what a run costs to serve is never sent to a page.
 *
 * The composer asks POST /chat/quote as its input changes and shows the line
 * ("142 files · 2,380 lines · 12 credits") with the price on its send
 * button; a turn sent without the confirmation of a price above the tier's
 * own gets the same quote back as a 409 `quote_confirm`, shown above the
 * composer with the button that sends it again. A conversion quoted over 40
 * credits also lists the resource's parts, each with its own quote.
 *
 * Pure — no fetch, no React — so tests/quote.test.mjs runs it. */

export type QuoteFlow = 'convert' | 'fix' | 'screenshot';

export interface Quote {
  flow: QuoteFlow;
  tier: string;
  files: number;
  /** Lines of Lua, JavaScript and HTML — shown, never what the price is made of. */
  lines: number;
  credits: number;
  /** What a run on this tier costs at least: today's price. */
  minCredits: number;
  /** Above the minimum: the turn is sent with `confirm_quote`. */
  needsConfirm: boolean;
  /** false: the server could not count the request and estimated it. */
  exact: boolean;
}

/** One part of a whole resource (a top-level folder, or the files beside
 * them), with its own quote. */
export interface PartQuote extends Quote { part: string }

const isCount = (v: unknown): v is number => typeof v === 'number' && Number.isSafeInteger(v) && v >= 0;

/** A quote as the server sends it, or null for anything else — a page never
 * shows a price it could not read. */
export function parseQuote(value: unknown): Quote | null {
  if (!value || typeof value !== 'object') return null;
  const q = value as Record<string, unknown>;
  if (q.flow !== 'convert' && q.flow !== 'fix' && q.flow !== 'screenshot') return null;
  if (typeof q.tier !== 'string' || !q.tier || !isCount(q.files) || !isCount(q.lines)
    || !isCount(q.credits) || q.credits < 1 || !isCount(q.min_credits) || q.min_credits < 1
    || q.credits < q.min_credits) return null;
  return { flow: q.flow, tier: q.tier, files: q.files, lines: q.lines, credits: q.credits,
    minCredits: q.min_credits, needsConfirm: q.credits > q.min_credits, exact: q.exact !== false };
}

/** The parts next to a quote; [] when the server offers none (it does over
 * 40 credits, for a resource with more than one part). */
export function parseParts(value: unknown): PartQuote[] {
  if (!Array.isArray(value)) return [];
  const parts: PartQuote[] = [];
  for (const item of value) {
    const quote = parseQuote(item);
    const part = (item as { part?: unknown } | null)?.part;
    if (!quote || typeof part !== 'string' || !part) return [];
    parts.push({ ...quote, part });
  }
  return parts.length > 1 ? parts : [];
}

const n = (value: number) => value.toLocaleString('en-US');
const count = (value: number, word: string) => `${n(value)} ${word}${value === 1 ? '' : 's'}`;

/** "142 files · 2,380 lines · 12 credits" — backend size_quote.summary. A
 * build sent with screenshots has no lines of the user's to count. */
export function quoteLine(q: Quote): string {
  if (q.flow === 'screenshot') return `${count(q.files, 'screenshot')} · ${count(q.credits, 'credit')}`;
  return countLine(q.files, q.lines, count(q.credits, 'credit'));
}

/** "3 files · 1,240 lines", then what it costs when that is known — "2
 * credits", or QUOTE_LOADING_INLINE while the server is asked. The page's own
 * count of what is attached, before (or without) the server's quote. */
export function countLine(files: number, lines: number, price?: string | null): string {
  const counted = `${count(files, 'file')} · ${count(lines, 'line')}`;
  return price ? `${counted} · ${price}` : counted;
}

/** The price part of countLine while the quote is asked for. */
export const QUOTE_LOADING_INLINE = 'working out the price…';

/** What a turn sent at a quote carries: the price the button showed, and the
 * confirmation the server asks for above the minimum. */
export function quoteTurn(q: Pick<Quote, 'credits' | 'needsConfirm'>): { expected_credits: number; confirm_quote?: true } {
  return q.needsConfirm ? { expected_credits: q.credits, confirm_quote: true } : { expected_credits: q.credits };
}

/** "client/" → "client/"; the files beside the folders → "Files in the root". */
export function partLabel(part: string): string {
  return part === 'root files' ? 'Files in the root' : part;
}

/** A part's button: "client/ · 34 files · 1,204 lines · 14 credits". */
export function partLine(p: PartQuote): string {
  return `${partLabel(p.part)} · ${quoteLine(p)}`;
}

/** A quote the server sent back instead of running the turn (409
 * quote_confirm): what was asked, to send again confirmed. */
export interface QuoteNotice {
  quote: Quote;
  parts: PartQuote[];
  action: 'build' | 'convert' | 'fix';
  /** build: a message the composer holds again, or a plan card's Generate. */
  source: 'message' | 'plan';
  text: string;
  tier: string;
}

export function quoteNoticeFrom(detail: unknown, action: string, text: string, tier: string): QuoteNotice | null {
  if (!detail || typeof detail !== 'object') return null;
  const d = detail as Record<string, unknown>;
  if (d.error !== 'quote_confirm' || (action !== 'build' && action !== 'convert' && action !== 'fix')) return null;
  const quote = parseQuote(d.quote);
  if (!quote) return null;
  return { quote, parts: parseParts(d.parts), action, source: action === 'build' && !text.trim() ? 'plan' : 'message',
    text: text.trim(), tier };
}

/** Whether the notice still speaks about what would be sent: the same mode,
 * and for a build the same tier and — for a message — the same words. */
export function quoteNoticeShown(notice: QuoteNotice | null,
  now: { text: string; tier: string; mode: string }): notice is QuoteNotice {
  if (!notice) return false;
  if (notice.action !== 'build') return now.mode === notice.action;
  if (now.mode !== 'build' || notice.tier !== now.tier) return false;
  return notice.source === 'plan' || notice.text === now.text.trim();
}

/** What the notice says: the quote, in the server's words for it. */
export function quoteNoticeText(notice: QuoteNotice): string {
  const what = notice.action === 'convert' ? 'conversion' : notice.action === 'fix' ? 'fix' : 'build';
  return `This ${what} is priced by its size: ${quoteLine(notice.quote)}. Nothing has been charged yet — confirm the price to start.`;
}

/** The notice's confirm button. */
export function quoteConfirmLabel(notice: QuoteNotice): string {
  const verb = notice.action === 'convert' ? 'Convert' : notice.action === 'fix' ? 'Fix' : 'Generate';
  return `${verb} · ${count(notice.quote.credits, 'credit')}`;
}

/** What the composer shows for a quote it is waiting for or could not get. */
export const QUOTE_LOADING = 'Working out the price…';
export const QUOTE_FAILED = 'Couldn’t work out the price. Check your connection — it is asked again when you change anything.';

/** How long the composer waits after the last change before it asks. */
export const QUOTE_DEBOUNCE_MS = 500;

/** The state of the composer's quote for what it holds now. */
export interface QuoteState {
  quote: Quote | null;
  parts: PartQuote[];
  loading: boolean;
  failed: boolean;
}

export const NO_QUOTE: QuoteState = { quote: null, parts: [], loading: false, failed: false };

/** POST /chat/quote's answer. `quote` null: the server prices these flows by
 * its other rules (credits v2) — the page then shows the catalog's price. */
export function quoteAnswer(value: unknown): { quote: Quote | null; parts: PartQuote[] } {
  const v = (value ?? {}) as { quote?: unknown; parts?: unknown };
  const quote = parseQuote(v.quote);
  return { quote, parts: quote ? parseParts(v.parts) : [] };
}

/** The price a quoted turn's button shows: the quote's once it is in, null
 * (no send yet) while it is asked for. */
export function quotedPrice(state: QuoteState): number | null {
  return state.quote ? state.quote.credits : null;
}
