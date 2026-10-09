/** The Plan step: the lines a planner prompt carries for the build rather than
 * for the user are hidden and sent back unchanged when the user edits it.
 * Pure, so tests/plan.test.mjs can run it. */

// Every planner prompt ends with these format lines (ai/prompt_builder_spec
// OUTPUT_FORMAT_RULES), now and then in bold, backticks or a list.
const FORMAT_TAIL_RE = /\n*[ \t>*_`-]*Output every file with a [*_`]*=== filename\.ext ===[*_`]* delimiter line above it\.[\s\S]*$/i;
// A plan made from a screenshot opens with the type the planner picked
// (prompt_builder_spec.with_type_line); the next revision reads it back. While
// it streams it is still in the planner's own spelling (bold, lowercase).
const TYPE_HEAD_RE = /^\s*[>*_#`-]*\s*resource type[*_`\s]*:[^\n]*(?:\n+|$)/i;

export function splitPlan(plan: string): { head: string; body: string; tail: string } {
  const h = plan.match(TYPE_HEAD_RE);
  const head = h ? h[0].trim() : '';
  const rest = h ? plan.slice(h[0].length) : plan;
  const m = rest.match(FORMAT_TAIL_RE);
  if (!m || m.index === undefined) return { head, body: rest.trim(), tail: '' };
  return { head, body: rest.slice(0, m.index).trim(), tail: rest.slice(m.index).trim() };
}

export function joinPlan(body: string, tail: string, head = ''): string {
  const main = head ? `${head}\n${body.trim()}` : body.trim();
  return tail ? `${main}\n\n${tail}` : main;
}
