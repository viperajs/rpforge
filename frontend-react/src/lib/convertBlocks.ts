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
 * resource (2+ file blocks) is Advanced, a single file Standard. The button
 * shows this price and sends it as expected_credits, so a disagreement is
 * refused by the server instead of charged. */
export function convertTier(code: string): 'standard' | 'advanced' {
  return countFileBlocks(code) >= 2 ? 'advanced' : 'standard';
}
