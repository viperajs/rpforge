// Guided first build (backend/first_build.py, 2026-12-10): a vague first
// idea gets a few questions before its free plan, and an account's first
// build starts from a plan. Pure: the card and the page only call these.

export type QuestionId = 'framework' | 'does' | 'ui' | 'topic';

export interface GuidedOption { value: string; label: string }

export interface GuidedQuestion {
  id: QuestionId;
  label: string;
  options: GuidedOption[];
  /** Prefilled: the framework the idea names or the user's last pick, a UI the idea names. */
  answer: string | null;
  /** Whether the user can type an answer of their own (every question but the framework). */
  free_text: boolean;
}

/** A questions message's content, in the user's language (`language`). */
export interface GuidedQuestions {
  idea: string;
  language: string;
  intro: string;
  submit: string;
  skip: string;
  free_text: string;
  questions: GuidedQuestion[];
  /** The fixed questions: the question model failed. */
  fallback: boolean;
}

/** The server's cap on one answer (first_build.MAX_ANSWER_CHARS). */
export const MAX_ANSWER_CHARS = 300;

/** The plan card's line while the account's first build would use its signup credit. */
export const FREE_CREDIT_LINE = 'This build uses your free credit. Edit the plan if anything is missing.';

/** Why the Plan switch can't be turned off on a first build. */
export const PLAN_LOCKED_NOTE = 'Your first build starts from a free plan, so you can check it before a credit is used.';

/** What the server's merge says for a UI pick (first_build.UI_LINES). */
export const UI_LINES: Record<string, string> = {
  none: 'no UI, chat commands and notifications only',
  nui: 'an NUI menu (its own HTML page)',
  ox_lib: 'ox_lib context menus and input dialogs, no HTML page of its own',
  'qb-menu': 'qb-menu menus, no HTML page of its own',
};

export interface PickState {
  /** The quick pick chosen per question (an option's value). */
  picked: Partial<Record<QuestionId, string>>;
  /** The user's own words per question; they win over a pick. */
  typed: Partial<Record<QuestionId, string>>;
}

/** The card's starting state: each question's prefill picked. */
export function initialPicks(q: GuidedQuestions): PickState {
  const picked: PickState['picked'] = {};
  for (const x of q.questions) if (x.answer) picked[x.id] = x.answer;
  return { picked, typed: {} };
}

/** What a question is answered with now: the user's own words, else the pick. */
export function answerOf(state: PickState, id: QuestionId): string {
  const typed = (state.typed[id] ?? '').trim();
  return typed || state.picked[id] || '';
}

/** What the card sends (ChatSendRequest.answers): every answered question. */
export function answersToSend(q: GuidedQuestions, state: PickState): Record<string, string> {
  const out: Record<string, string> = {};
  for (const x of q.questions) {
    const a = answerOf(state, x.id).slice(0, MAX_ANSWER_CHARS);
    if (a) out[x.id] = a;
  }
  return out;
}

/** "Make the plan" needs what the script does (the server's rule too). */
export function canSubmit(q: GuidedQuestions, state: PickState): boolean {
  return !q.questions.some((x) => x.id === 'does') || !!answerOf(state, 'does');
}

/** The framework the answers pick, for the page's picker. */
export function pickedFramework(state: PickState): string | null {
  return answerOf(state, 'framework') || null;
}

interface Msg { id: number; role: 'user' | 'assistant'; kind: string; questions?: GuidedQuestions }

/** The questions message a turn would answer: the last one with no message
 * of the user's after it (main._open_questions). */
export function openQuestionsId(messages: Msg[]): number | null {
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i];
    if (m.role === 'user') return null;
    if (m.kind === 'questions' && m.questions) return m.id;
  }
  return null;
}

/** The description the plan is made from, as the server merges it — for the
 * user's bubble while the turn runs (the server's own replaces it). */
export function mergedText(q: GuidedQuestions, answers: Record<string, string>): string {
  const lines: string[] = [];
  if (answers.framework) lines.push(`Framework: ${answers.framework}`);
  if (answers.does) lines.push(`What it does: ${answers.does}`);
  if (answers.ui) lines.push(`UI: ${UI_LINES[answers.ui] ?? answers.ui}`);
  if (answers.topic) {
    const label = q.questions.find((x) => x.id === 'topic')?.label || 'Details';
    lines.push(label.trim().endsWith('?') ? `${label} ${answers.topic}` : `${label}: ${answers.topic}`);
  }
  return `${q.idea.trimEnd()}\n\n${lines.join('\n')}`;
}

/** What the user's message after the questions shows: what they added to
 * the idea (the answers, or their own words), or null when it is the idea as
 * it was ("Plan anyway"). */
export function answersShown(q: GuidedQuestions, content: string): string | null {
  const idea = q.idea.trimEnd();
  if (!content.startsWith(idea)) return content;
  const rest = content.slice(idea.length).trim();
  return rest.replace(/^More detail:\s*/, '') || null;
}

export interface GuidedStatus {
  first_build?: boolean;
  free_credit?: boolean;
  first_pro_credits?: number | null;
  left: number;
}

/** The Plan switch stays on in Generate mode until the account's first
 * delivered build — while a free plan is left (with none, Plan off is the
 * only way to build). */
export function planLocked(status: GuidedStatus | null, mode: string): boolean {
  return mode === 'build' && !!status?.first_build && status.left > 0;
}

/** The tiers as this account pays for them: while its free first build may run
 * on Pro at a Standard build's price (`first_pro_credits`), the `plus` tier
 * carries that price for a build without screenshots (lib/creditsV2 buildPrice).
 * The server decides it again when the build is sent. */
export function withFirstBuild<T extends object>(tiers: Record<string, T> | null,
  status: GuidedStatus | null): Record<string, T & { first_build_credits?: number }> | null {
  const price = status?.first_pro_credits;
  if (!tiers?.plus || !Number.isSafeInteger(price) || (price as number) <= 0) return tiers;
  return { ...tiers, plus: { ...tiers.plus, first_build_credits: price as number } };
}

/** The plan card's line for a first build on the signup credit: what the
 * credit covers, and — on Standard, while the offer is open — that Pro would
 * take the same credit. `pro` is Pro's label. */
export function freeCreditLine(status: GuidedStatus | null, tier = 'standard', pro = 'Pro'): string | null {
  if (!status?.first_build || !status.free_credit) return null;
  return status.first_pro_credits && tier === 'standard'
    ? `${FREE_CREDIT_LINE} It can also run on ${pro} for the same credit.` : FREE_CREDIT_LINE;
}
