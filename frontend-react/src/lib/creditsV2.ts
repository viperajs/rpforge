/** Credits v2 — usage-based credits (backend pricing.py CREDITS_V2_*,
 * credits_v2.py) — as the pages read it. The server decides everything: whether
 * it is live, what is on sale, what each action costs. A page shows the new
 * pricing only once the server says `live`; before that every payload is the
 * one it always was and nothing here applies.
 *
 * Pure — no fetch, no React — so tests/creditsV2.test.mjs runs it. */
import type { TierCosts } from './catalog';
import { TIER_KEYS } from './catalog.ts';
import { convertLinePrice, type ConvertLineRule } from './convertBlocks.ts';

/** The Starter pack: bought once, never expires. */
export interface V2Pack {
  key: string;
  label: string;
  amount_cents: number;
  currency: string;
  credits: number;
}

/** Basic, Pro or Max: credits every month, and the most that rolls over. */
export interface V2Plan extends V2Pack {
  rollover_cap: number;
}

/** One row of "what common actions cost". `up_to`: charged by what the run
 *  really used, `credits` being the most it can cost. */
export interface V2Action {
  key: string;
  label: string;
  credits: number;
  up_to: boolean;
  note: string | null;
}

/** GET /credits/packs once the server is on credits v2 (pricing.v2_catalog). */
export interface CatalogV2 {
  credits_v2: { status: 'live'; live: true; starts_at: string };
  currency: string;
  credit_value_cents: number;
  packs: V2Pack[];
  plans: V2Plan[];
  rollover_pct: number;
  signup_credits: number;
  server_now: string;
  tiers: TierCosts;
  actions: V2Action[];
  /** Plans started before the switch keep their price and terms until then. */
  legacy_plans_until: string;
}

const isCount = (v: unknown): v is number => Number.isSafeInteger(v) && (v as number) > 0;
const bad = (): never => { throw new Error('Invalid credit catalog'); };

/** Whether GET /credits/packs answered with the v2 catalog: the server says
 *  so itself, in its `credits_v2` block. Anything else is the old catalog. */
export function isV2Catalog(value: unknown): boolean {
  const block = (value as { credits_v2?: { live?: unknown; status?: unknown } } | null)?.credits_v2;
  return !!block && block.live === true && block.status === 'live';
}

/** When the old catalog says the switch is scheduled: its start (ISO), so an
 *  open page re-reads the catalog then. null when it says nothing of the sort. */
export function scheduledStart(value: unknown): string | null {
  const block = (value as { credits_v2?: { live?: unknown; status?: unknown; starts_at?: unknown } } | null)?.credits_v2;
  if (!block || block.live === true || block.status !== 'scheduled' || typeof block.starts_at !== 'string') return null;
  return Number.isNaN(Date.parse(block.starts_at)) ? null : block.starts_at;
}

function sellable(item: V2Pack | undefined): boolean {
  return !!item && typeof item.key === 'string' && !!item.key && typeof item.label === 'string' && !!item.label
    && isCount(item.amount_cents) && isCount(item.credits)
    && typeof item.currency === 'string' && /^[A-Za-z]{3}$/.test(item.currency);
}

/** The v2 catalog, checked field by field — a page never quotes a number it
 *  could not read. Throws like parseCatalog. */
export function parseCatalogV2(value: unknown): CatalogV2 {
  const data = value as CatalogV2;
  if (!isV2Catalog(data)) bad();
  if (Number.isNaN(Date.parse(data.credits_v2.starts_at)) || Number.isNaN(Date.parse(data.server_now))
    || Number.isNaN(Date.parse(data.legacy_plans_until))) bad();
  if (typeof data.currency !== 'string' || !(data.credit_value_cents > 0)
    || !Number.isSafeInteger(data.rollover_pct) || data.rollover_pct < 0 || !isCount(data.signup_credits)) bad();
  if (!Array.isArray(data.packs) || !data.packs.length || !data.packs.every(sellable)) bad();
  if (!Array.isArray(data.plans) || !data.plans.length || !data.plans.every(sellable)
    || !data.plans.every((p) => Number.isSafeInteger(p.rollover_cap) && p.rollover_cap >= 0 && p.rollover_cap <= p.credits)) bad();
  for (const key of TIER_KEYS) {
    const tier = data.tiers?.[key];
    if (!tier || typeof tier.label !== 'string' || !tier.label || !isCount(tier.credits)) bad();
  }
  if (!Array.isArray(data.actions) || !data.actions.every((a) => a && typeof a.key === 'string' && !!a.key
    && typeof a.label === 'string' && !!a.label && Number.isSafeInteger(a.credits) && a.credits >= 0
    && typeof a.up_to === 'boolean' && (a.note === null || typeof a.note === 'string'))) bad();
  return data;
}

/** Whether two v2 catalogs quote the same thing (the server's clock aside). */
export function sameV2Prices(a: CatalogV2, b: CatalogV2): boolean {
  const item = (x: V2Pack, y: V2Pack) => x.key === y.key && x.label === y.label && x.amount_cents === y.amount_cents
    && x.credits === y.credits && x.currency === y.currency;
  return a.packs.length === b.packs.length && a.packs.every((p, i) => item(p, b.packs[i]))
    && a.plans.length === b.plans.length
    && a.plans.every((p, i) => item(p, b.plans[i]) && p.rollover_cap === b.plans[i].rollover_cap)
    && a.rollover_pct === b.rollover_pct && a.signup_credits === b.signup_credits
    && a.credit_value_cents === b.credit_value_cents
    && Date.parse(a.legacy_plans_until) === Date.parse(b.legacy_plans_until)
    && TIER_KEYS.every((k) => a.tiers[k].label === b.tiers[k].label && a.tiers[k].credits === b.tiers[k].credits)
    && a.actions.length === b.actions.length
    && a.actions.every((x, i) => x.key === b.actions[i].key && x.label === b.actions[i].label
      && x.credits === b.actions[i].credits && x.up_to === b.actions[i].up_to && x.note === b.actions[i].note);
}

const credits = (n: number) => `${n} ${n === 1 ? 'credit' : 'credits'}`;

/** "€0.053" — what one credit of a pack or plan costs. Three decimals: at
 *  five cents a credit, two would round every plan to the same price. */
export function perCredit(amountCents: number, count: number, currency: string): string {
  return new Intl.NumberFormat('en', {
    style: 'currency', currency, minimumFractionDigits: 3, maximumFractionDigits: 3,
  }).format(amountCents / count / 100);
}

/** What an action's row says it costs: "Free", "12 credits", "up to 12 credits". */
export function actionCost(action: V2Action): string {
  if (action.credits === 0) return 'Free';
  return action.up_to ? `up to ${credits(action.credits)}` : credits(action.credits);
}

/** "Unused credits roll over once, up to 190." — a plan's own rule. */
export function rolloverLine(plan: V2Plan): string {
  return plan.rollover_cap > 0
    ? `Unused credits roll over once, up to ${plan.rollover_cap}`
    : 'Unused credits expire at the end of the month';
}

// ─── Before every paid action ───────────────────────────────────────────────

/** What the other prices endpoint says (GET /credits/prices): whether the
 *  server is on credits v2, what the actions outside the model tiers cost and
 *  which actions are charged by real usage. */
export interface Prices {
  credits_v2: boolean;
  handling: number;
  ui_edit: number;
  ui_redesign: number;
  metered: string[];
  /** Sent only once the server is on credits v2: the Terms a checkout agrees
   *  to, when the switch was, how long plans from before keep their terms,
   *  what a verified account starts with and what a Standard build costs. */
  terms_version?: string;
  starts_at?: string;
  legacy_plans_until?: string;
  signup_credits?: number;
  standard_build?: number;
}

/** null for an answer that is not one (an older API, an outage's HTML). */
export function parsePrices(value: unknown): Prices | null {
  const data = value as Prices | null;
  if (!data || typeof data.credits_v2 !== 'boolean' || ![data.handling, data.ui_edit, data.ui_redesign].every(isCount)
    || !Array.isArray(data.metered) || !data.metered.every((m) => typeof m === 'string')) return null;
  return data;
}

/** Whether `action` ("fix", "convert", "parts") is charged by what the run
 *  really used — only ever on credits v2. */
export function isMetered(prices: Prices | null, action: string): boolean {
  return !!prices?.credits_v2 && prices.metered.includes(action);
}

/** The line a page shows before a paid action once the server is on credits
 *  v2: "This will use ~10 credits (balance: 190)". `balance` is what can pay
 *  for it — pack and plan credits — and is left out while unknown (signed
 *  out, still loading). `trial` adds the trial credits a tier that takes them
 *  can use instead. A metered action says the price is a ceiling. */
export function usageLine(cost: number, balance: number | null, opts: { metered?: boolean; trial?: number } = {}): string {
  const trial = opts.trial && opts.trial > 0 ? ` + ${opts.trial} trial` : '';
  const have = balance === null ? '' : ` (balance: ${balance}${trial})`;
  const line = `This will use ~${credits(cost)}${have}`;
  return opts.metered
    ? `${line}. You pay for what the run really uses, never more than ${cost}.`
    : `${line}.`;
}

/** The price on a button: "10 credits", or "up to 10 credits" when the charge
 *  follows real usage. */
export function priceLabel(cost: number, metered: boolean): string {
  return metered ? `up to ${credits(cost)}` : credits(cost);
}

/** A tier as GET /models/tiers sends it once the server is on credits v2. */
interface PricedTier {
  credits: number;
  screenshot_credits?: number;
  convert?: { max_chars: number; credits: number }[] | null;
  convert_lines?: ConvertLineRule | null;
  first_build_credits?: number;
  convert_credits?: number;
}

/** A build's price on `tier`: its screenshot price when the turn uses
 *  screenshots and the server sent one (credits v2), the account's free first
 *  build's when it has that offer (never with screenshots), else the tier's own. */
export function buildPrice(tier: PricedTier | null | undefined, screenshots: boolean): number | null {
  if (!tier) return null;
  if (screenshots) return isCount(tier.screenshot_credits) ? tier.screenshot_credits : tier.credits;
  return isCount(tier.first_build_credits) ? tier.first_build_credits : tier.credits;
}

/** A conversion's price on `tier` for `chars` characters of code — backend
 *  credits_v2.convert_price: the first size bracket the code fits, the last
 *  one past them all. Before credits v2 the server sends no brackets: then it
 *  is priced by its `lines` of Lua and JavaScript (`convert_lines`,
 *  2026-12-06), or the least a conversion on the tier costs (`convert_credits`)
 *  when the server says nothing of lines. */
export function convertPrice(tier: PricedTier | null | undefined, chars: number, lines = 0): number | null {
  if (!tier) return null;
  const brackets = tier.convert;
  const least = tier.convert_credits ?? tier.credits;
  if (!brackets?.length) return tier.convert_lines ? convertLinePrice(least, lines, tier.convert_lines) : least;
  const sorted = [...brackets].sort((a, b) => a.max_chars - b.max_chars);
  return (sorted.find((b) => chars <= b.max_chars) ?? sorted[sorted.length - 1]).credits;
}

/** A thread message, as far as the screenshot rule reads it. */
interface ThreadMessage {
  role: string;
  kind: string;
  generation_id?: number | null;
  images?: { available?: boolean }[];
}

/** Whether a build sent now uses screenshots already in the thread — backend
 *  image_store.images_for_turn: those sent with the user's messages since the
 *  thread's last delivered build. Such a build costs the screenshot price
 *  (credits v2) although the turn itself attaches none: Generate on a plan
 *  made from a screenshot. A screenshot the server has since deleted may still
 *  count here; the page then shows the higher price and the server charges
 *  the real, lower one — never the other way round. */
export function threadHasScreenshots(messages: ThreadMessage[]): boolean {
  let from = 0;
  messages.forEach((m, i) => {
    if (m.role === 'assistant' && m.kind === 'build' && m.generation_id) from = i + 1;
  });
  return messages.slice(from).some((m) => m.role === 'user' && !!m.images?.some((img) => img.available !== false));
}

// ─── Plans from before the switch ───────────────────────────────────────────

/** A monthly plan as GET /subscription sends it, as far as this reads it. */
interface PlanView {
  plan_key?: string | null;
  legacy?: boolean;
  /** The first moment after the old terms end (ISO). */
  legacy_until?: string | null;
  /** Where it goes then: a v2 plan that costs no more, or null — it ends. */
  legacy_move?: { plan_key: string; label: string; credits: number; amount_cents: number } | null;
}

/** A plan started before credits v2 keeps its price and terms for a while:
 *  the sentences the Account page and Pricing show under it, with what
 *  happens after (backend pricing.v2_plan_for_legacy — a price never goes up
 *  by itself). `lastDay` formats the old terms' last day from `legacy_until`
 *  (lib/halloween promoLastDay), `money` a price in cents. null for a v2
 *  plan, or while the server is not on credits v2. */
export function legacyPlanNote(
  sub: PlanView | null | undefined, lastDay: (iso: string) => string, money: (cents: number) => string,
): string | null {
  if (!sub?.legacy || !sub.legacy_until) return null;
  const keeps = `Your plan started before the new credits: it keeps its price, its credits and its carry-over rule until ${lastDay(sub.legacy_until)}.`;
  const to = sub.legacy_move;
  const after = to
    ? `From its first renewal after that it becomes ${to.label}: ${to.credits} credits a month for ${money(to.amount_cents)}, never more than you pay now.`
    : 'After that it ends with the month you paid for, because no plan costs as little, and nothing more is charged.';
  return `${keeps} ${after} You can pick another plan or cancel at any time.`;
}

/** "Basic", "Pro", "Max" for a v2 plan's key; null for a plan from before. */
export function planName(plans: V2Plan[], key: string | null | undefined): string | null {
  return plans.find((p) => p.key === key)?.label ?? null;
}


// ── Copy the site says only once the server is on credits v2 ─────────────────
// Every number is the server's (the catalog or GET /credits/prices): nothing
// here knows a price.

/** Under the home page's first button: what a verified account starts with. */
export function signupNote(signupCredits: number): string {
  return `${credits(signupCredits)} free when you verify your email: enough for one Standard build.`;
}

/** The home page's closing call: its heading and sentence. */
export function freeStart(signupCredits: number): { title: string; body: string } {
  return {
    title: 'Start with a free Standard build',
    body: `Verify your email and you get ${credits(signupCredits)}: enough for one Standard build. Every action shows what it will use before you run it, and a build that fails costs nothing.`,
  };
}

/** An action's price from the catalog's table ("up to 40 credits"), or null. */
export function actionPrice(actions: V2Action[], key: string): string | null {
  const action = actions.find((a) => a.key === key);
  return action ? actionCost(action) : null;
}

/** The home page's tool cards: the price line of the tools whose price is
 *  not one of the three tier prices. null → the card keeps its own words. */
export function toolPrices(actions: V2Action[]): { convert: string | null; fix: string | null; design: string | null; screenshot: string | null } {
  const single = actionPrice(actions, 'convert:standard');
  const resource = actionPrice(actions, 'convert:plus');
  const edit = actionPrice(actions, 'ui_edit');
  const redesign = actionPrice(actions, 'ui_redesign');
  const shotStandard = actionPrice(actions, 'screenshot:standard');
  const shotPro = actionPrice(actions, 'screenshot:pro');
  return {
    convert: single && resource ? `A single file ${single} · a whole resource ${resource}. You pay for what the run used.` : null,
    fix: actions.some((a) => a.key === 'fix:standard')
      ? `From ${actionPrice(actions, 'fix:standard')!.replace(/^up to /, '')}, by the size of the code. A fix that doesn't apply isn't charged.` : null,
    design: edit && redesign ? `One element ${edit} · a new design ${redesign}. Undo is free.` : null,
    screenshot: shotStandard && shotPro ? `Standard ${shotStandard} · RPForge 2.0 ${shotPro}.` : null,
  };
}

/** The Pricing page's meta description once the build saw the server on
 *  credits v2. `money` formats cents (lib/catalog formatPrice). */
export function pricingDescription(catalog: CatalogV2, money: (cents: number, currency: string) => string): string {
  const plan = catalog.plans[0];
  const pack = catalog.packs[0];
  const plans = plan ? `Monthly RP Forge plans from ${money(plan.amount_cents, plan.currency)} for ${credits(plan.credits)} a month` : 'RP Forge credits';
  const once = pack ? `, or the ${pack.label} pack once for ${money(pack.amount_cents, pack.currency)}` : '';
  return `${plans}${once}. Every action shows what it will use before you run it, a failed build costs nothing, and ${pack ? `${pack.label} ` : ''}pack credits never expire.`;
}

/** A landing page's closing sentence, which in the old unit promises "1 free
 *  credit" for a single-file conversion: under credits v2 it names what a
 *  verified account really starts with. Text without that promise is returned
 *  as it is. */
export function landingCta(body: string, signupCredits: number): string {
  return body.replace(/Verify your email for 1 free credit and convert a single file with it;/,
    `Verify your email for ${credits(signupCredits)} to start with, enough for one Standard build;`);
}

/** The two sections of the Terms that describe credits and plans, as they
 *  read once the server is on credits v2 (backend/legal.py TERMS_VERSION_V2).
 *  `switchDay` and `legacyLastDay` are dates already formatted from the
 *  server's own starts_at and legacy_plans_until; `disclosure` is the fixed
 *  sentence every version opens with (lib/legal.ts CREDIT_DISCLOSURE). */
export function termsV2(disclosure: string, switchDay: string, legacyLastDay: string): { credits: string; plans: string } {
  return {
    credits: `${disclosure} Credits are prepaid units used for RPForge services, not a deposit or investment. `
      + 'Each action uses credits for what it costs to run, so the cost varies by feature, model tier and the size of the job. '
      + 'The price is shown before every paid action. Where a price is shown as “up to”, the action is charged by what the run really used and never more than the price shown. '
      + 'Credits are reserved when an action starts and kept only for delivered output; a failed generation releases the reserved credits. '
      + 'Credits from the one-time Starter pack do not expire. Credits from a monthly plan belong to the billing month they are added in and expire when that month ends, with one exception: '
      + 'when the plan renews, the unused credits of the month that just ended roll over into the next month, up to that month’s plan credits. '
      + 'Rolled-over credits expire at the end of that next month and never roll over again. Credits from a monthly plan are spent before credits from packs. '
      + 'Your account balance combines purchased, monthly-plan and any promotional credits. '
      + `On ${switchDay} the credit unit changed: every credit held then was converted to the number of new credits one Standard build costs, so no balance buys less than it did before. `
      + 'Any refund required by law or provided under the Refund Policy is a reversal of a purchase, not a cash-redemption facility.',
    plans: 'A monthly plan (Basic, Pro or Max) is a subscription for a number of credits each month, chosen before checkout. '
      + 'It renews automatically every month at the price shown at checkout until you cancel it, and each paid month adds its credits once the payment is confirmed. '
      + 'You can cancel at any time in your account with one click: the plan stops renewing, no further payment is taken, and the month you paid for and its credits stay available until that month ends. '
      + 'Another plan takes effect from the next renewal; the current month is not changed or prorated. '
      + 'If a renewal payment fails, Stripe tries it again; that month adds no credits until it is paid, and the plan ends if it stays unpaid. '
      + `A plan started before ${switchDay} keeps its price, its credits (converted like every balance) and its earlier carry-over rule, up to half of the month’s plan size, until ${legacyLastDay}. `
      + 'From its first renewal after that date it moves to the largest current plan that costs no more than it does; a plan that costs less than every current plan ends with the month already paid for, and nothing more is charged. '
      + 'We will tell you before any change to the price of your plan takes effect, and you can cancel before it does.',
  };
}
