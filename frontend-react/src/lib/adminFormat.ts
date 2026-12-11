/** Number formatting, chart scales, list filters and small decisions for the
 * admin panel. Pure — no imports — so tests/adminFormat.test.mjs can load it
 * straight into node. */

const MINUS = '−';

/** Euros: cents for whole amounts, a third decimal below €1 (per-generation
 * costs like €0.153 would otherwise all read €0.15). */
export function eur(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  const abs = Math.abs(value);
  const digits = abs > 0 && abs < 1 ? 3 : 2;
  const text = abs.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits });
  return `${value < 0 ? MINUS : ''}€${text}`;
}

/** A percentage already in 0–100, one decimal. */
export function pct(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return `${value.toFixed(1)}%`;
}

/** A 0–1 share as a whole percent. */
export function share(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return `${Math.round(value * 100)}%`;
}

export function num(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return value.toLocaleString('en-US');
}

/** A y-axis from 0 to just above `maxValue` in round steps (1/2/5 × 10ⁿ), at
 * most six intervals. `integer` keeps steps whole (counts never get 0.5). */
export function niceScale(maxValue: number, integer = false): { max: number; ticks: number[] } {
  if (!(maxValue > 0)) return integer ? { max: 1, ticks: [0, 1] } : { max: 1, ticks: [0, 0.5, 1] };
  let step = Math.pow(10, Math.floor(Math.log10(maxValue))) / 10;
  const multipliers = [1, 2, 5];
  let i = 0;
  while (Math.ceil(maxValue / (step * multipliers[i % 3])) > 6 || (integer && step * multipliers[i % 3] < 1)) {
    i += 1;
    if (i % 3 === 0) step *= 10;
  }
  const size = step * multipliers[i % 3];
  const decimals = Math.max(0, -Math.floor(Math.log10(size) + 1e-9));
  const count = Math.ceil(maxValue / size - 1e-9);
  const ticks = Array.from({ length: count + 1 }, (_, k) => Number((k * size).toFixed(decimals)));
  return { max: ticks[ticks.length - 1], ticks };
}

/** Which day indexes get an x-axis label: the first and last always, evenly
 * spaced in between, never more than `max`. */
export function dayTicks(days: string[], max: number): number[] {
  const n = days.length;
  if (n <= max) return days.map((_, i) => i);
  const step = (n - 1) / (max - 1);
  return Array.from(new Set(Array.from({ length: max }, (_, i) => Math.round(i * step))));
}

/** '2026-10-06' → 'Oct 6'. The date is a UTC calendar day from the server;
 * read it as such so no timezone moves it to the day before. */
export function shortDay(day: string): string {
  const [y, m, d] = day.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
}

/** The grey line under a tier's name in Admin → Overview's cost table — its
 * model, its price and, for screenshot builds, how many screenshots — as
 * separate parts. The table keeps each part whole and breaks the line only
 * between them: as one unbreakable line, "claude-sonnet-5-5 · 1 credit ·
 * 2 screenshots" made the Tier column 349 px wide and pushed the Ceiling
 * column out of the 1070 px panel at every desktop width. */
export function tierSubParts(row: { model: string; credits: number; credits_label?: string; images?: number }): string[] {
  const parts = [row.model, row.credits_label ?? `${row.credits} credit${row.credits === 1 ? '' : 's'}`];
  if (row.images) parts.push(`${row.images} screenshot${row.images === 1 ? '' : 's'}`);
  return parts;
}

/** Admin → Generations' Kind filter: each value is a generation type that
 * GET /admin/generations?type= filters on. '' lists every kind but free plans. */
export const GENERATION_KIND_FILTERS: { value: string; label: string }[] = [
  { value: '', label: 'All kinds' },
  { value: 'script', label: 'Builds and updates' },
  { value: 'convert', label: 'Conversions' },
  { value: 'fix', label: 'Fixes' },
  { value: 'handling', label: 'Handling tunes' },
  { value: 'chat_plan', label: 'Free plans' },
];

/** Whether a credit change or trial grant on user `targetId` (Admin → Users →
 * Credits) moved the signed-in admin's own balance. The navbar badge reads
 * /user/credits only on mount and on notifyCreditsChanged(), so that change
 * must notify it, or the badge keeps the old balance until a reload. */
export function changesOwnBalance(targetId: number, meId: number | null | undefined): boolean {
  return meId !== null && meId !== undefined && targetId === meId;
}

// Mirror backend main.MAX_ADMIN_CREDIT_CHANGE, CREDIT_ADJUSTMENTS_SHOWN and
// AdjustCreditsRequest's reason rule. The server enforces them either way.
export const MAX_CREDIT_CHANGE = 10_000;
export const CREDIT_ADJUSTMENTS_SHOWN = 20;
export const MIN_ADJUST_REASON = 3;

export type AdjustmentInput = { ok: true; delta: number; reason: string } | { ok: false; error: string };

/** The Adjust credits form, checked as the server checks it: a whole number
 * other than 0 within ±MAX_CREDIT_CHANGE (a leading + or −, either minus
 * sign), and a reason of at least MIN_ADJUST_REASON characters once trimmed. */
export function adjustmentInput(deltaText: string, reasonText: string): AdjustmentInput {
  const text = deltaText.trim().replace(/^−/, '-');
  if (!/^[+-]?\d+$/.test(text)) return { ok: false, error: 'Enter a whole number of credits (negative to remove)' };
  const delta = Number(text);
  if (delta === 0) return { ok: false, error: 'Enter a number of credits other than 0' };
  if (Math.abs(delta) > MAX_CREDIT_CHANGE) {
    return { ok: false, error: `One change is at most ${MAX_CREDIT_CHANGE.toLocaleString('en-US')} credits either way` };
  }
  const reason = reasonText.trim();
  if (reason.length < MIN_ADJUST_REASON) return { ok: false, error: 'Write why — it goes in the audit log' };
  return { ok: true, delta, reason };
}

/** A credit change with its sign: "+5", "−3" (a real minus sign). */
export function signedCredits(delta: number): string {
  return `${delta < 0 ? MINUS : '+'}${Math.abs(delta).toLocaleString('en-US')}`;
}

function credits(n: number): string {
  return `${n.toLocaleString('en-US')} credit${n === 1 ? '' : 's'}`;
}

/** The toast after an adjustment. When the floor at 0 cut a removal it says
 * so, since the balance moved by less than was typed. */
export function adjustResultText(r: { delta: number; requested: number; credits: number }): string {
  const after = `balance ${r.credits.toLocaleString('en-US')}`;
  if (r.delta !== r.requested) {
    return `The balance was ${Math.abs(r.delta).toLocaleString('en-US')}: removed ${credits(Math.abs(r.delta))}, `
      + `not ${Math.abs(r.requested).toLocaleString('en-US')} · ${after}`;
  }
  return `${r.delta > 0 ? 'Added' : 'Removed'} ${credits(Math.abs(r.delta))} · ${after}`;
}

const FAILURE_LABELS: Record<string, string> = {
  truncated: 'Cut off',
  incomplete: 'Incomplete',
  refusal: 'Refused',
  lua_compile: 'Lua error',
  screenshot_names: 'Copied name',
  validation: 'Validation',
  fix_not_applied: 'Fix failed',
  fix_no_change: 'Nothing to fix',
  unusable: 'Unusable',
  no_result: 'No result',
  cancelled: 'Cancelled',
};

/** Admin → Generations: why a failed generation delivered nothing.
 * `failure` is "<category>: <reason>" (main._failure_record), a crash's
 * category "error:<ExceptionClass>"; null on delivered rows and on rows from
 * before 2026-10-28, which never stored one. */
export function failureParts(failure: string | null | undefined): { label: string; reason: string } | null {
  if (!failure) return null;
  const at = failure.indexOf(': ');
  if (at < 0) return { label: 'Failed', reason: failure };
  const category = failure.slice(0, at);
  const reason = failure.slice(at + 2);
  if (category.startsWith('error:')) return { label: `Crash (${category.slice(6)})`, reason };
  return { label: FAILURE_LABELS[category] ?? category, reason };
}

/** Admin → Generations: what a failed row says next to why it failed — how a
 * build too big for one generation was run: "In parts" or "Core version"
 * (2026-11-30, main._chat_build records parts / core), and on rows from
 * before, "Build anyway" when it was sent past the size gate's warning
 * (confirm_large). Nothing on a delivered row. */
export function failedRowTags(row: { status: 'ok' | 'failed'; confirm_large?: boolean; parts?: boolean;
  core?: boolean }): string[] {
  if (row.status !== 'failed') return [];
  return [row.parts ? 'In parts' : '', row.core ? 'Core version' : '', row.confirm_large ? 'Build anyway' : '']
    .filter(Boolean);
}

/** What a model call's stop reason means, in the admin's words. A refusal may
 * name its policy category ("refusal:cyber"). */
const STOP_REASONS: Record<string, string> = {
  end_turn: 'finished',
  max_tokens: 'cut off at the output limit',
  refusal: 'refused',
  interrupted: 'interrupted',
  stop_sequence: 'stop sequence',
  pause_turn: 'paused',
  none: 'no reason given',
};

function stopReasonText(reason: string): string {
  const [name, detail] = reason.split(':');
  const said = STOP_REASONS[name] ?? name;
  return detail ? `${said} (${detail})` : said;
}

/** The stage a run ended in, as /admin/generations reads it off last_stage. */
const STAGE_LABELS: Record<string, string> = { generate: 'generate', validate: 'validate', correct: 'correct' };

/** Admin → Generations' Flow column (2026-12-06): which tool ran. A build sent
 * screenshots is its own flow, a conversion is never a build. */
export const FLOW_LABELS: Record<string, string> = {
  generate: 'Generate', screenshot: 'Screenshot', convert: 'Convert', fix: 'Fix', design: 'Design mode',
  handling: 'Handling', plan: 'Plan',
};

export function flowLabel(flow: string | null | undefined): string {
  return flow ? FLOW_LABELS[flow] ?? flow : '—';
}

/** Admin → Generations: how a failed run went, under why it failed — the stage
 * it ended in, what each model call stopped on (in order), the output tokens
 * billed and how many model calls it made. Only what the row has: rows from
 * before 2026-11-30 have none of it, and say nothing. */
export function runDetail(row: { stop_reason?: string | null; output_tokens?: number | null;
  attempts?: number | null; last_stage?: string | null; stage?: string | null;
  input_tokens?: number | null }): string | null {
  const parts: string[] = [];
  if (row.last_stage) {
    // The stage in three words (2026-12-06), then the run's own words for it.
    const stage = row.stage ? STAGE_LABELS[row.stage] ?? row.stage : null;
    parts.push(stage ? `Ended in ${stage} (${row.last_stage})` : `Ended while ${row.last_stage}`);
  }
  if (row.stop_reason) {
    const calls = row.stop_reason.split(',').map((r) => stopReasonText(r.trim())).filter(Boolean);
    if (calls.length) parts.push(`${calls.length === 1 ? 'the model call' : 'the model calls'}: ${calls.join(' → ')}`);
  }
  const n = (v: number) => v.toLocaleString('en-US');
  if (typeof row.input_tokens === 'number' && typeof row.output_tokens === 'number') {
    parts.push(`${n(row.input_tokens)} input and ${n(row.output_tokens)} output tokens`);
  } else if (typeof row.output_tokens === 'number') parts.push(`${n(row.output_tokens)} output tokens`);
  if (typeof row.attempts === 'number') {
    parts.push(row.attempts === 0 ? 'no model call was made' : `${row.attempts} model call${row.attempts === 1 ? '' : 's'}`);
  }
  return parts.length ? parts.join(' · ') : null;
}

/** What each of those tags means, for its tooltip. */
export const ROW_TAG_HINTS: Record<string, string> = {
  'In parts': 'Too big for one generation: written file by file, at a price by its size',
  'Core version': 'Too big for one generation: a core first version at the tier\u2019s own price',
  'Build anyway': 'Sent past the size warning with Build anyway',
};

/** Admin → Security → Connection check. The backend takes the visitor's IP
 * from one request header (CLIENT_IP_HEADER, cf-connecting-ip in production)
 * for every per-IP limit. That is right only while the proxy in front of it
 * overwrites the header; a backend reachable past the proxy would believe
 * whatever a client typed into it. The page tests it from where a visitor
 * stands: one request with this made-up address in the header — a
 * documentation address (TEST-NET-3) no real client can have. */
export const PROBE_IP = '203.0.113.77';

/** What came of the request that carried PROBE_IP: the server answered and
 * `ip` is who it thinks we are; it never got to our API (the proxy or the
 * browser stopped it); or our API refused it for a reason of its own. */
export type SpoofProbe = { result: 'answered'; ip: string } | { result: 'refused' } | { result: 'unknown' };

/** A failed probe request: an error our own API answered with (JSON with a
 * `detail` — the admin session ran out, a rate limit) says nothing about the
 * header; anything else — a network or CORS failure, a proxy's block page —
 * means the request was stopped on the way. */
export function spoofProbeFromError(err: unknown): SpoofProbe {
  const body = err && typeof err === 'object' ? (err as { body?: unknown }).body : undefined;
  const ours = Boolean(body) && typeof body === 'object' && (body as { detail?: unknown }).detail !== undefined;
  return { result: ours ? 'unknown' : 'refused' };
}

export interface SpoofVerdict { state: 'safe' | 'unsafe'; text: string }

/** What the probe showed about `header`, in the panel's words; null when
 * there is nothing to say (no header configured, or the check could not run). */
export function spoofVerdict(header: string, probe: SpoofProbe): SpoofVerdict | null {
  if (!header || probe.result === 'unknown') return null;
  if (probe.result === 'refused') {
    return { state: 'safe', text: `Checked: a request carrying a made-up address in ${header} was refused before it `
      + 'reached the server, so a visitor cannot set it.' };
  }
  if (probe.ip === PROBE_IP) {
    return { state: 'unsafe', text: `The server accepted a made-up address (${PROBE_IP}) that this browser put in ${header}. `
      + 'Requests reach the backend without passing the proxy that should set it, so anyone can choose their IP: '
      + 'per-IP limits, sign-in lockouts and the one-free-credit-per-network rule can all be bypassed.' };
  }
  return { state: 'safe', text: `Checked: a made-up address sent in ${header} from this browser arrived as ${probe.ip}. `
    + 'The proxy overwrites the header, so a visitor cannot set it.' };
}

// ── Admin → Credits (credits v2, backend credits_v2.py) ──────────────────────

/** GET /admin/credits-v2 `status`. */
export interface V2AdminStatus {
  status: 'off' | 'scheduled' | 'live' | string;
  live: boolean;
  starts_at: string;
  enabled: boolean;
  ready: boolean;
  not_ready_reason: string | null;
  basis_measured: boolean;
  basis_source: string | null;
  migrated_at: string | null;
  factor: number | null;
}

/** One row of GET /admin/credits-v2 `actions`. */
export interface V2AdminAction {
  key: string;
  label: string;
  metered: boolean;
  runs: number;
  delivered: number;
  failed: number;
  credits_charged: number;
  credits_quoted: number | null;
  cost_eur: number;
  failed_cost_eur: number;
  avg_cost_eur: number | null;
  p90_cost_eur: number | null;
  margin: number | null;
  realised_margin: number | null;
  credits_now: number | null;
  basis_p90_eur: number | null;
  basis_source: string | null;
}

/** The switch in two words, and what that means. */
export function v2StatusText(s: V2AdminStatus): { label: string; hint: string } {
  const start = s.starts_at.slice(0, 16).replace('T', ' ');
  if (s.live) return { label: 'Live', hint: `The server switched to credits v2 (start ${start} UTC). The switch is not undone by turning the flag off.` };
  if (s.status === 'scheduled') return { label: 'Scheduled', hint: `CREDITS_V2_ENABLED is on; the server switches at ${start} UTC, at the first request after it.` };
  if (s.enabled) return { label: 'Waiting', hint: `The start (${start} UTC) has passed but the switch was not made: ${s.not_ready_reason ?? 'not ready'}.` };
  return { label: 'Off', hint: 'CREDITS_V2_ENABLED is not set. Nothing changes: the old credits, packs and plan are on sale.' };
}

/** A margin's colour: at or above the target, positive but under it, or a loss. */
export function v2MarginTone(margin: number | null, target: number): 'good' | 'warn' | 'bad' | 'none' {
  if (margin === null) return 'none';
  if (margin >= target) return 'good';
  return margin >= 0 ? 'warn' : 'bad';
}


/** A margin percentage, a loss with the same minus sign as its euros. */
export function marginPct(value: number | null | undefined): string {
  return pct(value).replace('-', MINUS);
}

/** A generation's margin cell (2026-12-07): "€0.72 · 60.0%", red when the run
 * lost money. A failed run brought nothing in, so it has no percentage; a row
 * from before margins were recorded has none at all. */
export function marginCell(row: { margin_eur?: number | null; margin_pct?: number | null }):
  { text: string; negative: boolean } {
  const value = row.margin_eur;
  if (value === null || value === undefined || Number.isNaN(value)) return { text: '—', negative: false };
  const share = row.margin_pct === null || row.margin_pct === undefined ? '' : ` · ${marginPct(row.margin_pct)}`;
  return { text: `${eur(value)}${share}`, negative: value < 0 };
}

/** What the margin was counted from: "€0.378 a credit (pack)". */
export function revenueNote(row: { net_per_credit_eur?: number | null; revenue_source?: string | null;
  credits_charged: number }): string {
  if (row.net_per_credit_eur === null || row.net_per_credit_eur === undefined) return '';
  if (!row.credits_charged) return 'Nothing charged: the cost is the loss.';
  const source: Record<string, string> = {
    pack: 'the buyer’s packs', subscription: 'the buyer’s plan', mixed: 'plan and pack credits',
    floor: 'the floor — no payment known for these credits',
  };
  return `${eur(row.net_per_credit_eur)} a credit (${source[row.revenue_source ?? ''] ?? row.revenue_source ?? 'unknown'})`;
}

/** Actual cost ÷ estimated cost: "1.08×"; over 1 the run cost more than quoted. */
export function accuracyText(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return `${value.toFixed(2)}×`;
}

/** A flow's suggested OUTPUT_RATIO, or how many runs it still needs. */
export function ratioSuggestion(row: { suggested: number | null; runs: number; min_runs: number }): string {
  if (row.suggested === null || row.suggested === undefined) return `needs ${row.min_runs} runs (has ${row.runs})`;
  return row.suggested.toFixed(2);
}

/** The periods the margin table can show. */
export const MARGIN_DAYS = [7, 30] as const;

/** A purchase's status in Admin → Payments (`Purchase.payment_status`): its
 * pill and one-line hint. A refunded or disputed purchase was paid and then
 * reversed (backend _apply_payment_reversal) — until 2026-12-09 it read
 * "Not paid", as if the customer had left checkout. */
export type PaymentTone = 'ok' | 'warn' | 'bad' | 'muted';
export function paymentStatus(status: string): { label: string; tone: PaymentTone; hint: string } {
  switch (status) {
    case 'paid':
      return { label: 'Paid', tone: 'ok', hint: 'The money arrived and the credits were granted.' };
    case 'pending':
      return { label: 'Not paid', tone: 'warn', hint: 'The customer opened checkout and left — no money, no credits.' };
    case 'refunded':
      return { label: 'Refunded', tone: 'warn',
        hint: 'Refunded in full in Stripe: no longer revenue, and its credits were taken back (never below zero).' };
    case 'disputed':
      return { label: 'Disputed', tone: 'bad',
        hint: 'The card’s bank opened a dispute: no longer revenue, and its credits were taken back (never below zero).' };
    default:
      return { label: status, tone: 'muted', hint: 'A status this panel does not know.' };
  }
}

/** Admin → Payments' Status filter: each value is a status that
 * GET /admin/payments?status= takes (main.admin_payments' pattern). */
export const PAYMENT_STATUS_FILTERS: { value: string; label: string }[] = [
  { value: '', label: 'Every status' },
  ...['paid', 'pending', 'refunded', 'disputed'].map((value) => ({ value, label: paymentStatus(value).label })),
];

/** What a refund or dispute took back, from its credit_ledger rows; null when
 * none names the purchase (a reversal from before 2026-12-09). */
export function removedCreditsText(row: { status: string; credits_removed?: number | null }): string | null {
  if (row.status !== 'refunded' && row.status !== 'disputed') return null;
  if (row.credits_removed === null || row.credits_removed === undefined) return null;
  if (row.credits_removed === 0) return 'no credits left to remove';
  return `${num(row.credits_removed)} credit${row.credits_removed === 1 ? '' : 's'} removed`;
}

/* ── Price tables (backend pricing.py PRICE_TABLES) ───────────────────── */

/** One price table as GET /admin/overview's `price_schedule` lists it.
 * `valid_from_local` is the server's own wall time in `timezone`
 * ("2027-01-01 00:00") — shown as written, never moved into the browser's. */
export interface PriceTableRow {
  id: string;
  valid_from: string;
  valid_from_local: string;
  packs: Record<string, { regular_cents: number; launch_cents: number }>;
  /** [from credits a month, cents per credit], in order. */
  subscription_rates: [number, number][];
}

export interface PriceSchedule {
  timezone: string;
  server_now: string;
  /** The table the server charges right now. */
  active: PriceTableRow;
  /** The next one; `changes` is false while it is still a copy of the active
   *  table's prices (the placeholder the owner has not filled in). */
  next: (PriceTableRow & { changes: boolean }) | null;
  tables: (PriceTableRow & { state: 'past' | 'active' | 'scheduled' })[];
  /** What is charged instead of the table, when one of the other switches is on. */
  overridden_by: 'credits_v2' | 'prices_2027' | null;
  /** Live monthly plans started under an earlier table: they keep its rates. */
  subscriptions_on_earlier_table: number;
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** "1 Jan 2027, 00:00" from the server's "2027-01-01 00:00". Anything else is
 * shown as it came. */
export function tableDate(local: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2})$/.exec(local);
  const month = m ? MONTHS[Number(m[2]) - 1] : undefined;
  return m && month ? `${Number(m[3])} ${month} ${m[1]}, ${m[4]}:${m[5]}` : local;
}

/** The Overview's line: "Active prices: 2026, next change: 1 Jan 2027, 00:00
 * (Europe/Sofia)", or "…, next change: none scheduled". */
export function priceScheduleLine(s: Pick<PriceSchedule, 'active' | 'next' | 'timezone'>): string {
  const next = s.next ? `${tableDate(s.next.valid_from_local)} (${s.timezone})` : 'none scheduled';
  return `Active prices: ${s.active.id}, next change: ${next}`;
}

/** What the owner should know beside the line, most urgent first: something
 * else is being charged, the next table is still a copy, plans on an earlier
 * table. Empty when there is nothing to say. */
export function priceScheduleNotes(s: PriceSchedule): { tone: 'warn' | 'info'; text: string }[] {
  const notes: { tone: 'warn' | 'info'; text: string }[] = [];
  if (s.overridden_by === 'credits_v2') {
    notes.push({ tone: 'warn', text: 'Credits v2 is live (CREDITS_V2_ENABLED): its own prices are charged, not this table.' });
  } else if (s.overridden_by === 'prices_2027') {
    notes.push({ tone: 'warn', text: 'The 2027 formula prices are live (PRICES_2027_ENABLED): they are charged, not this table.' });
  }
  if (s.next && !s.next.changes) {
    notes.push({ tone: 'warn', text: `Table ${s.next.id} is still a copy of table ${s.active.id}: the switch on ${tableDate(s.next.valid_from_local)} changes no price until it is filled in (backend/pricing.py PRICE_TABLES).` });
  }
  const kept = s.subscriptions_on_earlier_table;
  if (kept > 0) {
    notes.push({ tone: 'info', text: `${kept.toLocaleString('en-US')} live monthly plan${kept === 1 ? '' : 's'} started under an earlier table and ${kept === 1 ? 'keeps' : 'keep'} its price, also for a size change. Nothing moves ${kept === 1 ? 'it' : 'them'} automatically.` });
  }
  return notes;
}

/** "20+ €0.35 · 50+ €0.32 · 150+ €0.31": a table's monthly-plan rates. */
export function planRatesText(rates: [number, number][]): string {
  return rates.map(([from, cents]) => `${from}+ €${(cents / 100).toFixed(2)}`).join(' · ');
}

/** Admin → Visitors' line about Forge, the helper in the corner (last 30 days). */
export function buddyLine(b: {
  visits: number; opened_visits: number; opened_share: number; users: number; opened_users: number;
  opened_user_share: number; tips_viewed: number; hidden: number;
}): string {
  const parts = [`tips opened in ${share(b.opened_share)} of visits (${num(b.opened_visits)} of ${num(b.visits)})`];
  if (b.users > 0) parts.push(`by ${share(b.opened_user_share)} of signed-in users (${num(b.opened_users)} of ${num(b.users)})`);
  parts.push(`${num(b.tips_viewed)} ${b.tips_viewed === 1 ? 'tip' : 'tips'} viewed`);
  parts.push(`hidden ${num(b.hidden)} ${b.hidden === 1 ? 'time' : 'times'}`);
  return `Forge helper, last 30 days: ${parts.join(' · ')}`;
}
