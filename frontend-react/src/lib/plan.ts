import type { ChatMessage } from './chat';

/** The Plan step: the lines a planner prompt carries for the build rather than
 * for the user are hidden and sent back unchanged when the user edits it.
 * Pure, so tests/plan.test.mjs can run it. */

// Every planner prompt ends with these format lines (ai/prompt_builder_spec
// OUTPUT_FORMAT_RULES), now and then in bold, backticks or a list (bulleted or
// numbered: a "1." left behind in the body changed the plan on an edit).
const FORMAT_TAIL_RE = /\n*[ \t>*_`-]*(?:\d+[.)][ \t]*[*_`]*)?Output every file with a [*_`]*=== filename\.ext ===[*_`]* delimiter line above it\.[\s\S]*$/i;
// A plan opens with its type, the one the planner picked from a screenshot or
// the one the server decided (prompt_builder_spec.with_type_line); the next
// revision reads it back. While a pick streams it is still in the planner's own
// spelling (bold, lowercase).
const TYPE_HEAD_RE = /^\s*[>*_#`-]*\s*resource type[*_`\s]*:[^\n]*(?:\n+|$)/i;
// The framework line, when the planner runs it onto the type line ("Resource
// type: ECONOMIC. Framework: QBCore. Build …"): the plan's text, not the
// type's (prompt_builder_spec._RUN_ON_FRAMEWORK_RE).
const RUN_ON_FRAMEWORK_RE = /[*_`]*framework[*_`\s]*:/i;

export function splitPlan(plan: string): { head: string; body: string; tail: string } {
  const h = plan.match(TYPE_HEAD_RE);
  let head = '';
  let rest = plan;
  if (h) {
    const label = h[0].indexOf(':') + 1;
    const runOn = h[0].slice(label).search(RUN_ON_FRAMEWORK_RE);
    const cut = runOn >= 0 ? label + runOn : h[0].length;
    head = (runOn >= 0 ? h[0].slice(0, cut).replace(/[\s.,;:|\u2014\u2013-]+$/, '') : h[0]).trim();
    rest = plan.slice(cut);
  }
  const m = rest.match(FORMAT_TAIL_RE);
  if (!m || m.index === undefined) return { head, body: rest.trim(), tail: '' };
  return { head, body: rest.slice(0, m.index).trim(), tail: rest.slice(m.index).trim() };
}

export function joinPlan(body: string, tail: string, head = ''): string {
  const main = head ? `${head}\n${body.trim()}` : body.trim();
  return tail ? `${main}\n\n${tail}` : main;
}

// A plan's "Framework: X" line decides what it is built for when it is one of
// its first three non-empty lines (backend script_preprocess._stated_framework,
// which the build's framework_mismatch guard reads).
const FRAMEWORK_LINE_RE = /^[\s>*_#`-]*framework[*_`\s]*:(.*)$/i;
const FRAMEWORK_NAMES: [string, RegExp][] = [
  ['Qbox', /\bqbox\b|\bqbx(?:_core)?\b/i],
  ['QBCore', /\bqb[- ]?core\b/i],
  ['ESX', /\besx\b|\bes_extended\b/i],
  ['Standalone', /\bstandalone\b|\bno framework\b|\bnone\b/i],
];

/** The framework a plan's head line states (the first one it names), or null. */
export function statedFramework(plan: string): string | null {
  const head = plan.split(/\r\n|\r|\n/).filter((line) => line.trim()).slice(0, 3);
  for (const line of head) {
    const m = line.match(FRAMEWORK_LINE_RE);
    if (!m) continue;
    let first: [number, string] | null = null;
    for (const [fw, re] of FRAMEWORK_NAMES) {
      const at = m[1].search(re);
      if (at >= 0 && (!first || at < first[0] || (at === first[0] && fw < first[1]))) first = [at, fw];
    }
    if (first) return first[1];
  }
  return null;
}

/** The framework a plan card warns it is written for, when that is not the
 * picked one (a build would be refused): the server's verdict on the stored
 * plan, or, while the user edits it, the framework the edited plan's head line
 * states, which is what the server reads first. */
export function planFrameworkConflict(serverFw: string | null | undefined, picked: string | null,
  edited?: string | null): string | null {
  if (picked === null) return null;    // a chat for another game: no framework to pick
  const fw = (edited ? statedFramework(edited) : null) || serverFw || null;
  return fw && fw !== picked ? fw : null;
}

/** Whether a plan card shows its editor: only while it is the plan Generate
 * builds. A card keeps its state when the thread is re-read (the plan keeps its
 * id), so one left in Edit when it was built from, or when a newer plan came,
 * stayed a textarea with no buttons whose text went nowhere. The draft stays in
 * the card: a build that fails leaves its plan the active one. */
export function planCardEditing(editing: boolean, active: boolean): boolean {
  return editing && active;
}

/** The longest edited plan the server takes back, head and tail included
 * (backend main.MAX_PLAN_CHARS). A revision may be longer: it is built as it
 * is, and an edit of it has to be shortened first. */
export const MAX_PLAN_CHARS = 16000;

/** How many characters an edited plan is over MAX_PLAN_CHARS (0 when it fits,
 * or when there is no edit), counted as the server counts: stripped, in code
 * points. The card says so and keeps Generate off; its textarea had a
 * maxLength of 15000 that stopped all typing in a longer plan without a word. */
export function planEditOverBy(edited?: string | null, cap: number = MAX_PLAN_CHARS): number {
  if (!edited) return 0;
  return Math.max(0, Array.from(edited.trim()).length - cap);
}

/** Why a plan turn can't carry the card's unsent edit — it is over the cap the
 * server allows an edited plan (twice over is a strike there) — or null when
 * it fits. The card keeps its own Generate off; this is for a change typed in
 * the composer with Plan on, which had sent the edit unchecked. */
export function planEditTooLong(edited: string | null | undefined, cap: number = MAX_PLAN_CHARS): string | null {
  const over = planEditOverBy(edited, cap);
  if (!over) return null;
  return `The plan you are editing is ${(cap + over).toLocaleString('en-US')} characters — an edited plan can be at `
    + `most ${cap.toLocaleString('en-US')}. Shorten it or cancel the edit, then send your change.`;
}

/** A plan turn sent from the composer. While the active plan is being edited
 * the edit goes with it: the server revises the edit (and records it) rather
 * than the stored plan, which dropped the edit without a word. */
export function planTurn(text: string, edited?: string): { action: 'plan'; text: string; plan?: string } {
  return edited ? { action: 'plan', text, plan: edited } : { action: 'plan', text };
}

/** The plan Generate builds: the newest plan with nothing built from it yet
 * (no build after it, nor one still running), or null. */
export function activePlanId(messages: Pick<ChatMessage, 'id' | 'role' | 'kind'>[]): number | null {
  const last = messages.reduce((acc, m, i) => (m.role === 'assistant' && m.kind === 'plan' ? i : acc), -1);
  if (last < 0 || messages.slice(last + 1).some((m) => m.kind === 'build' || m.kind === 'pending')) return null;
  return messages[last].id;
}

/** When the page reads GET /chat/plan-status again by itself, in ms: once a
 * free plan is left again (the server's `next_free_in`), while none is. With
 * none left the composer can't send a plan, the only turn that asked again, so
 * until 2026-10-10 the Plan switch said "0 left" until a reload. Null while a
 * plan is left, and when a cap of 0 never frees one. */
export function planStatusRecheckMs(status: { left: number; next_free_in?: number | null } | null): number | null {
  if (!status || status.left > 0 || status.next_free_in == null) return null;
  return Math.max(1, status.next_free_in) * 1000;
}

/** What the active plan's buttons allow, and whether the page shows its note on
 * a balance short of the picked tier (the price, the balance, a one-click
 * "Use <tier>" switch — lib/credits affordableTier — and Buy credits).
 * `planWaiting`: a plan card is waiting for Generate (activePlanId). Editing a
 * plan is free, so a short balance locks Generate only, and the note shows
 * while the next message builds (Plan off) or a plan card waits, Plan on too:
 * until 2026-10-10 Plan on hid it and locked Edit as well, two grey buttons
 * and no word why. */
export function planControls(s: {
  busy: boolean; running: boolean; priced: boolean; short: boolean;
  mode: string; planOn: boolean; planWaiting: boolean;
}): { canGenerate: boolean; canEdit: boolean; shortNote: boolean } {
  return {
    canGenerate: !s.busy && !s.running && s.priced && !s.short,
    canEdit: !s.busy && !s.running,
    shortNote: s.short && s.mode === 'build' && (!s.planOn || s.planWaiting),
  };
}
