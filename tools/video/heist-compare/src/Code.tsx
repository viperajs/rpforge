import React from 'react';
import { C, F } from './theme';
import type { Block } from './data';

// Lua, enough to colour a snippet: comments, strings, numbers, keywords, calls.
const KW = new Set(['local', 'function', 'end', 'if', 'then', 'else', 'elseif', 'return', 'for', 'in', 'do', 'while',
  'and', 'or', 'not', 'nil', 'true', 'false', 'break', 'repeat', 'until']);
const COLOR: Record<string, string> = { kw: '#c792ea', str: '#a6e3a1', num: '#f7a26c', fn: '#82aaff', com: '#5d6588', id: '#e4e7f5', p: '#9aa3c7', ws: '' };
type Tok = [string, string];

function tokenize(s: string): Tok[] {
  const out: Tok[] = [];
  let i = 0;
  while (i < s.length) {
    const r = s.slice(i);
    let m: RegExpMatchArray | null;
    if ((m = r.match(/^--.*/))) out.push(['com', m[0]]);
    else if ((m = r.match(/^'(?:[^'\\]|\\.)*'|^"(?:[^"\\]|\\.)*"/))) out.push(['str', m[0]]);
    else if ((m = r.match(/^\d+(?:\.\d+)?/))) out.push(['num', m[0]]);
    else if ((m = r.match(/^[A-Za-z_]\w*/))) {
      const w = m[0];
      out.push([KW.has(w) ? 'kw' : /^\s*\(/.test(r.slice(w.length)) ? 'fn' : 'id', w]);
    } else if ((m = r.match(/^\s+/))) out.push(['ws', m[0]]);
    else { m = [r[0]] as unknown as RegExpMatchArray; out.push(['p', r[0]]); }
    i += m[0].length;
  }
  return out;
}

// Soft wrap like an editor: break between tokens (or inside one too long for a
// row), continuation rows indented four past the line's own indent, no number.
function wrap(text: string, cols: number): Tok[][] {
  const indent = (text.match(/^ */) as RegExpMatchArray)[0].length;
  const rows: Tok[][] = [[]];
  let col = 0;
  const newRow = () => { rows.push([['ws', ' '.repeat(indent + 4)]]); col = indent + 4; };
  for (let [k, t] of tokenize(text)) {
    if (k === 'ws' && col + t.length > cols) { newRow(); continue; }
    while (col + t.length > cols && t.length > 0) {
      if (col > indent + 4 && t.length <= cols - indent - 4) { newRow(); continue; }
      const room = Math.max(1, cols - col);
      rows[rows.length - 1].push([k, t.slice(0, room)]); t = t.slice(room); newRow();
    }
    if (t) { rows[rows.length - 1].push([k, t]); col += t.length; }
  }
  return rows;
}

export const Code: React.FC<{ blocks: Block[]; size: number; cols: number; accent?: string }> = ({ blocks, size, cols, accent = C.red }) => {
  const lh = Math.round(size * 1.55), gutter = size * 3.2;
  return (
    <div style={{ fontFamily: F.mono, fontSize: size, lineHeight: `${lh}px`, color: COLOR.id }}>
      {blocks.map((b, bi) => (
        <div key={bi} style={{ marginTop: bi ? size * 0.9 : 0 }}>
          <div style={{ fontFamily: F.ui, fontWeight: 600, fontSize: size * 0.78, color: C.muted, letterSpacing: 0.5, marginBottom: size * 0.35 }}>
            {b.file}
          </div>
          {b.lines.map(([n, text, hot], li) => n === null ? (
            <div key={li} style={{ paddingLeft: gutter, color: '#4b5275', height: lh * 0.8, lineHeight: `${lh * 0.8}px` }}>⋮</div>
          ) : wrap(text, cols).map((row, ri) => (
            <div key={`${li}-${ri}`} style={{ display: 'flex', whiteSpace: 'pre', background: hot ? 'rgba(255,59,78,0.13)' : 'transparent',
              boxShadow: hot ? `inset 4px 0 0 ${accent}` : 'none' }}>
              <span style={{ width: gutter, flex: 'none', textAlign: 'right', paddingRight: size * 0.9, color: hot ? accent : '#4b5275', fontWeight: hot ? 600 : 400 }}>
                {ri === 0 ? n : ''}
              </span>
              <span>{row.map(([k, t], ti) => <span key={ti} style={{ color: COLOR[k] || undefined }}>{t}</span>)}</span>
            </div>
          )))}
        </div>
      ))}
    </div>
  );
};
