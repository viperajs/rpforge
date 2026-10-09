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
