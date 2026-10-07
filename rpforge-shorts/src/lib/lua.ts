// A small Lua highlighter for the code shown on screen. It only has to look
// right for the samples in config.ts, not parse Lua.

export type TokenKind = 'keyword' | 'string' | 'number' | 'comment' | 'call' | 'plain' | 'punct';
export type Token = {text: string; kind: TokenKind};

const KEYWORDS = new Set([
  'and', 'break', 'do', 'else', 'elseif', 'end', 'false', 'for', 'function', 'if', 'in',
  'local', 'nil', 'not', 'or', 'repeat', 'return', 'then', 'true', 'until', 'while',
]);

const TOKEN = /(--.*$)|('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_]*)|(\s+)|([^\sA-Za-z0-9_'"]+)/g;

export const tokenizeLine = (line: string): Token[] => {
  const out: Token[] = [];
  for (const m of line.matchAll(TOKEN)) {
    const [text, comment, str, num, ident, space] = m;
    if (comment) out.push({text, kind: 'comment'});
    else if (str) out.push({text, kind: 'string'});
    else if (num) out.push({text, kind: 'number'});
    else if (ident) {
      const next = line.slice((m.index ?? 0) + text.length).trimStart();
      out.push({
        text,
        kind: KEYWORDS.has(ident) ? 'keyword' : next.startsWith('(') ? 'call' : 'plain',
      });
    } else if (space) out.push({text, kind: 'plain'});
    else out.push({text, kind: 'punct'});
  }
  return out;
};

export const TOKEN_COLORS: Record<TokenKind, string> = {
  keyword: '#fb923c',
  string: '#fdba74',
  number: '#fcd34d',
  comment: '#52525b',
  call: '#f4f4f5',
  plain: '#d4d4d8',
  punct: '#a1a1aa',
};
