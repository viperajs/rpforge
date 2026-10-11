import React from 'react';
import {C, FONT} from '../brand';

// Restrained highlighting: brand orange for keywords, peach for strings,
// greys for the rest — no rainbow.
const KEYWORDS = new Set([
  'local', 'function', 'end', 'if', 'then', 'not', 'return', 'and', 'or',
  'else', 'elseif', 'for', 'in', 'do', 'while', 'nil', 'true', 'false',
]);

type Tok = {text: string; color: string};

const tokenize = (line: string): Tok[] => {
  const out: Tok[] = [];
  const re = /('[^']*'|"[^"]*")|(\b[A-Za-z_][A-Za-z0-9_]*\b)|(\d+)|(\s+)|(.)/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(line))) {
    const [all, str, word, num, space] = m;
    if (str) out.push({text: all, color: C.peach});
    else if (word) {
      const next = line.slice(re.lastIndex).trimStart()[0];
      out.push({
        text: all,
        color: KEYWORDS.has(word) ? C.accent : next === '(' ? '#f4f4f5' : '#c9c9d1',
      });
    } else if (num) out.push({text: all, color: C.peach});
    else if (space) out.push({text: all, color: C.body});
    else out.push({text: all, color: C.subtle});
  }
  return out;
};

/**
 * Lua with line numbers. `chars[i]` is how many characters of line i are
 * visible (-1 = the line hasn't started); `caretLine` puts a block caret
 * after that line.
 */
export const Code: React.FC<{
  lines: readonly string[];
  chars: number[];
  size: number;
  lineHeight: number;
  caretLine: number | null;
  caretOn: boolean;
  caretOpacity?: number;
}> = ({lines, chars, size, lineHeight, caretLine, caretOn, caretOpacity = 1}) => (
  <div style={{fontFamily: FONT.mono, fontSize: size, lineHeight: `${lineHeight}px`, fontWeight: 450}}>
    {lines.map((line, i) => {
      const shown = Math.max(0, Math.min(line.length, chars[i] ?? -1));
      const visible = (chars[i] ?? -1) >= 0 || caretLine === i;
      let left = shown;
      return (
        <div key={i} style={{display: 'flex', height: lineHeight, opacity: visible ? 1 : 0}}>
          <span style={{width: size * 2.4, flexShrink: 0, textAlign: 'right', paddingRight: size * 1.1, color: C.faint}}>
            {i + 1}
          </span>
          <span style={{whiteSpace: 'pre'}}>
            {tokenize(line).map((t, k) => {
              if (left <= 0) return null;
              const piece = t.text.slice(0, left);
              left -= piece.length;
              return (
                <span key={k} style={{color: t.color}}>
                  {piece}
                </span>
              );
            })}
            {caretLine === i && (
              <span
                style={{
                  display: 'inline-block',
                  width: size * 0.6,
                  height: size * 1.15,
                  marginLeft: 2,
                  verticalAlign: '-0.2em',
                  background: C.accent,
                  opacity: caretOn ? caretOpacity : 0,
                }}
              />
            )}
          </span>
        </div>
      );
    })}
  </div>
);
