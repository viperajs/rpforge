// A '=== name.ext ===' header line (optionally inside a comment) followed by a
// newline starts a file block — backend ai_generator._CONVERT_HEADER_RE, which
// the server runs on the TRIMMED code. Only a header that names a file counts:
// a Lua file's own section comments ('-- === Config ===') are its code, never
// another file. Horizontal whitespace only keeps it linear: the old
// `\s*[^\n=]+\s*` form took seconds per keystroke on a '===' line followed by a
// long run of spaces.
const FILE_HEADER_RE = /^(?:--|<!--|\/\*|\/\/)?[ \t]*===[ \t]*[^\s=][^\n=]*\.[A-Za-z0-9]{1,8}[ \t]*===[^\n]*\n/gm;

export function countFileBlocks(text: string): number {
  return (text.trim().match(FILE_HEADER_RE) || []).length;
}

/** The converter's price tier for `code` — backend main._convert_tier: a whole
 * resource (2+ file blocks) runs on Pro (`plus`), a single file on Standard. The
 * button shows this price and sends it as expected_credits, so a disagreement is
 * refused by the server instead of charged. */
export function convertTier(code: string): 'standard' | 'plus' {
  return countFileBlocks(code) >= 2 ? 'plus' : 'standard';
}

// The same header with the file's name captured — backend _convert_blocks.
const NAMED_HEADER_RE = /^(?:--|<!--|\/\*|\/\/)?[ \t]*===[ \t]*([^\s=][^\n=]*\.[A-Za-z0-9]{1,8})[ \t]*===[^\n]*\n/gm;
// The files a conversion's lines are counted in — backend model_tiers.CONVERT_CODE_EXTENSIONS.
const CODE_EXTENSIONS = ['.lua', '.js'];

/** Lines holding anything but spaces, tabs and carriage returns — backend
 * ai_generator._code_lines. */
function codeLines(text: string): number {
  let n = 0;
  for (const line of text.split('\n')) if (line.replace(/[ \t\r\f\v]/g, '') !== '') n += 1;
  return n;
}

/** The lines of Lua and JavaScript a conversion is priced by — backend
 * ai_generator.convert_lines (2026-12-06): a whole resource, the lines of its
 * .lua and .js files; a single file, all of its lines; blank lines never. */
export function convertLines(code: string): number {
  const text = code.trim();
  const heads = [...text.matchAll(NAMED_HEADER_RE)];
  if (heads.length < 2) return codeLines(text);
  let n = 0;
  heads.forEach((m, i) => {
    const name = m[1].trim().toLowerCase();
    if (!CODE_EXTENSIONS.some((ext) => name.endsWith(ext))) return;
    const start = (m.index ?? 0) + m[0].length;
    const end = i + 1 < heads.length ? heads[i + 1].index ?? text.length : text.length;
    n += codeLines(text.slice(start, end));
  });
  return n;
}

/** How GET /models/tiers says a conversion is priced by its lines (backend
 * model_tiers.convert_line_rule): `included` lines at the tier's price, then
 * `step_credits` more for every further `step` lines or part of them. */
export interface ConvertLineRule { included: number; step: number; step_credits: number }

/** A conversion's price by its lines — backend model_tiers.convert_credits. */
export function convertLinePrice(tierCredits: number, lines: number, rule: ConvertLineRule): number {
  const extra = Math.max(0, lines - rule.included);
  return tierCredits + rule.step_credits * Math.ceil(extra / rule.step);
}

/** Whether the server asks to confirm the price first (too_large_to_convert)
 * — backend model_tiers.convert_in_parts. */
export function convertNeedsConfirm(lines: number, rule: ConvertLineRule | null | undefined): boolean {
  return !!rule && lines > rule.included;
}
