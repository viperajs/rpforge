/** Paying for a credit pack with USDC on Base (the pricing page's "Pay with"
 * selector, /pay-crypto and Admin → Crypto payments). Pure: what the pages say and decide, nothing that calls the
 * API (lib/cryptoPayApi.ts) and nothing about money — the pack's price,
 * credits, bonus and the USDC amount all come from the server
 * (backend/crypto_pay.py), which takes them from the same place card checkout
 * does. The receiving address is never in this bundle: it arrives inside the
 * signed-in user's own open order and is shown on /pay-crypto only. */

export const PAY_CRYPTO_PATH = '/pay-crypto';

/** The owner's sentences; backend/crypto_pay.py holds the same two
 * (tests/test_crypto_pay.py CopyTest). */
export const WARNING_TEXT = 'Send USDC on the Base network only. Send the exact amount. Other coins or networks can\'t be recovered.';
export const UNAVAILABLE_TEXT = 'Crypto payments temporarily unavailable';

export const EXPLORER_TX_URL = 'https://basescan.org/tx/';

export type OrderStatus = 'pending' | 'submitted' | 'approved' | 'rejected' | 'expired';
export type AutoCheck = 'match' | 'mismatch' | 'not_found' | 'too_early';

export interface CryptoPack {
  key: string;
  label: string;
  credits: number;
  bonus_credits: number;
  total_credits: number;
  promo: string | null;
  /** The pack's price in cents of `currency`: checkout's own. */
  amount: number;
  currency: string;
  /** The order's amount ends in one of nine cents between these. */
  usdc_from: string;
  usdc_to: string;
}

export interface CryptoOrder {
  id: string;
  status: OrderStatus;
  pack: string;
  pack_label: string;
  credits: number;
  bonus_credits: number;
  total_credits: number;
  /** What the approval added, every bonus included; null until approved. */
  credits_granted: number | null;
  promo: string | null;
  amount: number;
  currency: string;
  usdc_amount: string;
  fx_rate: string;
  fx_date: string | null;
  /** Only while the order is open. */
  address: string | null;
  /** Only while it waits for the payment. */
  qr_svg: string | null;
  created_at: string;
  expires_at: string;
  submitted_at: string | null;
  decided_at: string | null;
  tx_hash: string | null;
  explorer_url: string | null;
  auto_check: AutoCheck | null;
  auto_check_detail: string | null;
  checked_at: string | null;
  reject_reason: string | null;
  can_submit: boolean;
}

export interface CryptoPage {
  /** The server's clock when it answered: the countdowns run on it. */
  now: string;
  available: boolean;
  unavailable_text: string | null;
  network: string;
  token: string;
  warning: string;
  packs: CryptoPack[];
  rate: { usd_per_eur: string; date: string | null; stale: boolean } | null;
  order_minutes: number;
  max_open: number;
  open: number;
  terms_version: string;
  refund_policy_version: string;
  orders: CryptoOrder[];
}

// ─── "Pay with" in the pricing page's review box ─────────────────────────────

export type PayMethod = 'card' | 'crypto';
export const PAY_METHODS: readonly PayMethod[] = ['card', 'crypto'];
export const DEFAULT_METHOD: PayMethod = 'card';
export const PAY_WITH_LABEL = 'Pay with:';
export const METHOD_LABELS: Record<PayMethod, string> = { card: 'Card', crypto: 'Crypto (USDC)' };
export const PACKS_ONLY_HINT = 'Crypto available for packs only';
export const CRYPTO_CONTINUE = 'Continue with crypto';
/** window.open's third argument for the order's tab. */
export const NEW_TAB_FEATURES = 'noopener,noreferrer';

/** What the review box is about: a one-time pack, or a monthly plan. */
export type PurchaseKind = 'pack' | 'plan';

/** GET /crypto/quote: public. `enabled` — the server takes crypto payments
 * at all; `available` — an order can be priced right now; the packs are the
 * ones /pay-crypto lists. Never an address. */
export interface CryptoQuote {
  enabled: boolean;
  available: boolean;
  unavailable_text: string | null;
  network: string;
  token: string;
  order_minutes: number;
  packs: CryptoPack[];
}

/** A pack as the pricing page shows it: card checkout's own numbers. */
export interface ShownPack {
  key: string;
  amount_cents: number;
  currency: string;
  credits: number;
  bonus_credits: number;
}

/** The quote's pack for the pack the page shows, or null: no quote, no usable
 * rate, a pack the quote does not list, or one it prices differently (a price
 * or a promo that changed between the two reads). A USDC total is never put
 * beside a card price it was not made from. */
export function quotedPack(quote: CryptoQuote | null, shown: ShownPack | null): CryptoPack | null {
  if (!quote || !quote.enabled || !quote.available || !shown) return null;
  const pack = quote.packs.find((p) => p.key === shown.key);
  if (!pack) return null;
  const same = pack.amount === shown.amount_cents && pack.currency.toLowerCase() === shown.currency.toLowerCase()
    && pack.credits === shown.credits && pack.bonus_credits === shown.bonus_credits;
  return same ? pack : null;
}

/** The selector's Crypto option: whether there is a selector at all, whether
 * the option can be picked, and the line under it when it cannot. */
export interface CryptoChoice { shown: boolean; disabled: boolean; hint: string | null }

export function cryptoChoice(quote: CryptoQuote | null, kind: PurchaseKind, pack: CryptoPack | null): CryptoChoice {
  // A server that takes no crypto payments: no selector, the box as it always was.
  if (!quote || !quote.enabled) return { shown: false, disabled: true, hint: null };
  if (kind === 'plan') return { shown: true, disabled: true, hint: PACKS_ONLY_HINT };
  if (!pack) return { shown: true, disabled: true, hint: quote.unavailable_text || UNAVAILABLE_TEXT };
  return { shown: true, disabled: false, hint: null };
}

/** The method the box is in: the user's choice, or Card while Crypto cannot be picked. */
export function methodInForce(chosen: PayMethod, choice: CryptoChoice): PayMethod {
  return choice.disabled ? DEFAULT_METHOD : chosen;
}

/** The choice carried into the next selection: kept from pack to pack, back
 * to Card when a monthly plan is selected. */
export function methodAfterSelect(chosen: PayMethod, kind: PurchaseKind): PayMethod {
  return kind === 'plan' ? DEFAULT_METHOD : chosen;
}

/** The Total line's amount: the range an order of this pack lands in
 * ("5.61 to 5.69 USDC on Base") and, once the order exists, its own amount
 * ("5.66 USDC on Base"). */
export function cryptoTotalText(pack: Pick<CryptoPack, 'usdc_from' | 'usdc_to'>, network: string,
                                order?: Pick<CryptoOrder, 'usdc_amount'> | null): string {
  return order ? `${order.usdc_amount} USDC on ${network}` : `${packUsdcText(pack)} on ${network}`;
}

/** The main button in Crypto: the owner's label, or what stands in its way. */
export function cryptoButtonLabel(state: { busy: boolean; signedIn: boolean }): string {
  if (state.busy) return 'Creating your order…';
  return state.signedIn ? CRYPTO_CONTINUE : 'Sign in to continue with crypto';
}

/** The Account page's line about the user's crypto orders, or null when they
 * have none (GET /crypto/orders/summary: counts, nothing else). */
export function ordersSummary(counts: { total: number; pending: number; submitted: number }): string | null {
  if (!counts || counts.total <= 0) return null;
  const parts: string[] = [];
  if (counts.pending > 0) parts.push(`${counts.pending} waiting for your payment`);
  if (counts.submitted > 0) parts.push(`${counts.submitted} waiting for review`);
  return parts.length > 0 ? `${parts.join(', ')}.` : 'No open orders.';
}

// ─── The transaction hash ────────────────────────────────────────────────────

const TX_RE = /^0x[0-9a-fA-F]{64}$/;
const EXPLORER_LINK_RE = /^https?:\/\/(?:www\.)?basescan\.org\/tx\/(0x[0-9a-fA-F]{64})(?:[/?#].*)?$/;

/** The hash in what the user pasted — the hash itself or its basescan.org
 * link, which is what a wallet's "view transaction" copies — in lower case,
 * or null when there is none. */
export function txHashFrom(text: string): string | null {
  const value = text.trim();
  if (TX_RE.test(value)) return value.toLowerCase();
  const link = EXPLORER_LINK_RE.exec(value);
  return link ? link[1].toLowerCase() : null;
}

/** Why the field's text cannot be sent, or null: nothing typed is no problem yet. */
export function txHashProblem(text: string): string | null {
  const value = text.trim();
  if (!value || txHashFrom(value)) return null;
  if (/^0x[0-9a-fA-F]{40}$/.test(value)) {
    return 'That is a wallet address. Paste the transaction hash: 0x followed by 64 characters.';
  }
  return 'Enter the transaction hash: 0x followed by 64 characters (0-9, a-f).';
}

export const shortHash = (hash: string) => (hash.length > 20 ? `${hash.slice(0, 10)}…${hash.slice(-8)}` : hash);

// ─── The countdown ───────────────────────────────────────────────────────────

const parse = (iso: string) => Date.parse(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`);

/** Whole seconds until `expiresAt` on the server's clock: `serverNow` is the
 * `now` of the answer that arrived at `receivedAt` (the page's clock), and
 * `clientNow` is the page's clock at this moment. A visitor whose own clock
 * is an hour off still sees the 30 minutes the server counts. Never negative;
 * 0 for dates it cannot read. */
export function secondsLeft(expiresAt: string, serverNow: string, receivedAt: number, clientNow: number): number {
  const end = parse(expiresAt);
  const start = parse(serverNow);
  if (Number.isNaN(end) || Number.isNaN(start)) return 0;
  const now = start + Math.max(0, clientNow - receivedAt);
  return Math.max(0, Math.ceil((end - now) / 1000));
}

/** 1799 → "29:59". */
export function countdownText(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

// ─── What an order says ──────────────────────────────────────────────────────

export type Tone = 'ok' | 'warn' | 'bad' | 'muted';

/** The order's state in the user's words. */
export function statusLabel(order: Pick<CryptoOrder, 'status' | 'auto_check' | 'credits_granted'>): string {
  switch (order.status) {
    case 'pending': return 'Waiting for your payment';
    case 'submitted': return order.auto_check === 'match' ? 'Payment found, waiting for approval' : 'Waiting for review';
    case 'approved': return order.credits_granted
      ? `Approved, ${order.credits_granted} ${order.credits_granted === 1 ? 'credit' : 'credits'} added`
      : 'Approved, credits added';
    case 'rejected': return 'Rejected';
    case 'expired': return 'Expired';
    default: return order.status;
  }
}

export function statusTone(status: string): Tone {
  if (status === 'approved') return 'ok';
  if (status === 'rejected') return 'bad';
  if (status === 'expired') return 'muted';
  return 'warn';
}

/** The automatic check's result as a badge (Admin → Crypto payments). */
export function checkLabel(check: string | null | undefined): string {
  switch (check) {
    case 'match': return 'Match';
    case 'mismatch': return 'Mismatch';
    case 'not_found': return 'Not found';
    case 'too_early': return 'Too early';
    default: return 'Not checked';
  }
}

export function checkTone(check: string | null | undefined): Tone {
  if (check === 'match') return 'ok';
  if (check === 'mismatch' || check === 'too_early') return 'bad';
  if (check === 'not_found') return 'warn';
  return 'muted';
}

/** What the order's owner is told once a hash is on it. Approval is by hand,
 * so a match is not a grant and the sentence says so. */
export function checkLine(order: Pick<CryptoOrder, 'status' | 'auto_check' | 'auto_check_detail'>): string | null {
  if (order.status !== 'submitted') return null;
  if (order.auto_check === 'match') {
    return `${order.auto_check_detail ?? 'We found your payment on Base.'} An admin confirms each payment by hand; your credits are added once it is approved.`;
  }
  return order.auto_check_detail ?? 'We have not checked this transaction yet.';
}

/** "5.61 to 5.69 USDC": the range an order of this pack lands in. */
export const packUsdcText = (pack: Pick<CryptoPack, 'usdc_from' | 'usdc_to'>) => `${pack.usdc_from} to ${pack.usdc_to} USDC`;

/** The pack's own name out of the checkout label ("<name> — 10 credits" →
 *  the name): the credits are written beside it, bonus included, by
 *  creditsText, and the label's count would say them twice. A label without
 *  the dash is the name. */
export function packName(label: string): string {
  return label.split(/\s+[—–-]\s+/)[0].trim() || label;
}

/** "10 credits" / "60 credits (50 + 10 bonus)". */
export function creditsText(item: { credits: number; bonus_credits: number; total_credits: number }): string {
  const total = `${item.total_credits} ${item.total_credits === 1 ? 'credit' : 'credits'}`;
  return item.bonus_credits > 0 ? `${total} (${item.credits} + ${item.bonus_credits} bonus)` : total;
}

/** A line for an approved order that added more than it showed (a bonus for a
 *  first purchase is decided when the payment is approved, as at card
 *  checkout), or null. */
export function grantedLine(order: Pick<CryptoOrder, 'status' | 'total_credits' | 'credits_granted'>): string | null {
  const granted = order.credits_granted ?? 0;
  if (order.status !== 'approved' || granted <= order.total_credits) return null;
  const extra = granted - order.total_credits;
  return `${granted} credits were added: ${order.total_credits} from the pack and ${extra} bonus ${extra === 1 ? 'credit' : 'credits'}.`;
}

/** Why no new order can be made right now, or null when one can. */
export function createBlocked(page: Pick<CryptoPage, 'available' | 'unavailable_text' | 'open' | 'max_open'>): string | null {
  if (!page.available) return page.unavailable_text || UNAVAILABLE_TEXT;
  if (page.open >= page.max_open) {
    return `You have ${page.open} open crypto orders, the most an account can have at once. Finish one, or wait for one to expire, before creating another.`;
  }
  return null;
}

/** The Terms version an order is made under. The server names the one in
 * force; it is sent back only when this bundle knows it (its /terms page shows
 * that text). A bundle from before a Terms change sends its own, and the
 * server answers "The policies have changed. Reload this page": nobody
 * accepts Terms the page could not show them. */
export function termsVersionToSend(server: string, known: readonly string[]): string {
  return known.includes(server) ? server : known[0];
}

/** The orders the page puts first: the ones still waiting for something. */
export const openOrders = (orders: CryptoOrder[]) => orders.filter((o) => o.status === 'pending' || o.status === 'submitted');
export const closedOrders = (orders: CryptoOrder[]) => orders.filter((o) => o.status !== 'pending' && o.status !== 'submitted');

/** Whether the page should ask the server again on its own: an order is
 * waiting for an admin (its credits may arrive any moment). */
export const waitingForReview = (orders: CryptoOrder[]) => orders.some((o) => o.status === 'submitted');

/** The orders whose credits were added between two reads of the list — the
 * balance in the navbar is re-read for them. */
export function newlyApproved(before: CryptoOrder[], after: CryptoOrder[]): CryptoOrder[] {
  const was = new Map(before.map((o) => [o.id, o.status]));
  return after.filter((o) => o.status === 'approved' && was.has(o.id) && was.get(o.id) !== 'approved');
}

// ─── Admin ───────────────────────────────────────────────────────────────────

export interface AdminCryptoOrder {
  id: string;
  status: OrderStatus;
  created_at: string;
  expires_at: string;
  submitted_at: string | null;
  decided_at: string | null;
  user_id: number;
  user_email: string | null;
  pack: string;
  pack_label: string;
  credits: number;
  bonus_credits: number;
  promo: string | null;
  credit_unit: number;
  amount_eur: number;
  usdc_amount: string;
  fx_rate: string;
  fx_date: string | null;
  tx_hash: string | null;
  explorer_url: string | null;
  auto_check: AutoCheck | null;
  auto_check_detail: string | null;
  checked_at: string | null;
  tx_block_time: string | null;
  tx_from: string | null;
  reject_reason: string | null;
  purchase_id: string | null;
}

export interface AdminCryptoConfig {
  enabled: boolean;
  problems: string[];
  rate: { usd_per_eur: string; date: string | null; fetched_at: string; usable: boolean } | null;
  buffer_pct: number;
}

export interface AdminCryptoPage {
  items: AdminCryptoOrder[];
  has_more: boolean;
  waiting: number;
  config: AdminCryptoConfig;
}

export interface CryptoApproval {
  order: AdminCryptoOrder;
  granted: boolean;
  credits_granted: number;
  bonus_credits: number;
  email: string;
}

export const ADMIN_STATUS_FILTERS: { value: string; label: string }[] = [
  { value: '', label: 'All orders' },
  { value: 'submitted', label: 'Waiting for review' },
  { value: 'pending', label: 'Waiting for a hash' },
  { value: 'approved', label: 'Approved' },
  { value: 'rejected', label: 'Rejected' },
  { value: 'expired', label: 'Expired' },
];

export function adminStatusLabel(status: string): string {
  switch (status) {
    case 'submitted': return 'Waiting for review';
    case 'pending': return 'Waiting for a hash';
    case 'approved': return 'Approved';
    case 'rejected': return 'Rejected';
    case 'expired': return 'Expired';
    default: return status;
  }
}

/** Only an order with a hash that waits for a decision can be decided. */
export const canDecide = (o: Pick<AdminCryptoOrder, 'status' | 'tx_hash'>) => o.status === 'submitted' && !!o.tx_hash;
/** An order still waiting for its hash can be closed, not approved. */
export const canReject = (o: Pick<AdminCryptoOrder, 'status'>) => o.status === 'submitted' || o.status === 'pending';
/** Approving anything but a match has to be confirmed in so many words. */
export const needsConfirmation = (o: Pick<AdminCryptoOrder, 'auto_check'>) => o.auto_check !== 'match';

/** What became of the email an approval sends, as the server reports it. */
export function emailOutcomeText(outcome: string): string {
  switch (outcome) {
    case 'sent': return 'The confirmation email was sent.';
    case 'already': return 'The confirmation email had already been sent.';
    case 'failed': return 'The confirmation email could not be sent. Approve the order again to retry it.';
    case 'unverified': return 'No email: the account\'s address is not verified.';
    case 'opted_out': return 'No email: the user turned account emails off.';
    default: return 'No email was sent.';
  }
}

/** The toast after an approval: what was granted (or that it already had
 * been) and what became of the email. No name or address in it. */
export function approvalText(result: Pick<CryptoApproval, 'granted' | 'credits_granted' | 'bonus_credits' | 'email'>): string {
  const credits = `${result.credits_granted} ${result.credits_granted === 1 ? 'credit' : 'credits'}`;
  const bonus = result.bonus_credits > 0 ? ` (${result.bonus_credits} bonus included)` : '';
  const head = result.granted
    ? `Approved: ${credits} granted${bonus}.`
    : `This order was already approved: ${credits} granted${bonus}, nothing added now.`;
  return `${head} ${emailOutcomeText(result.email)}`;
}

/** The reason a rejection needs: 3 to 500 characters, shown to the user. */
export const REJECT_REASON_MIN = 3;
export const REJECT_REASON_MAX = 500;
export function rejectReasonProblem(text: string): string | null {
  const value = text.trim();
  if (value.length < REJECT_REASON_MIN) return 'Write a reason: the user sees it on their order.';
  if (value.length > REJECT_REASON_MAX) return `Keep the reason under ${REJECT_REASON_MAX} characters.`;
  return null;
}
