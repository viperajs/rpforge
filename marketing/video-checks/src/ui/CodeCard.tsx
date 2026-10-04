import hljs from 'highlight.js/lib/core';
import lua from 'highlight.js/lib/languages/lua';
import {ramp} from '../fx';
import {C, F} from '../theme';

hljs.registerLanguage('lua', lua);

// github-dark, the theme the site loads for code blocks.
export const HLJS_CSS = `
.hl { color: #c9d1d9; }
.hl .hljs-keyword, .hl .hljs-type { color: #ff7b72; }
.hl .hljs-title, .hl .hljs-title.function_ { color: #d2a8ff; }
.hl .hljs-attr, .hl .hljs-literal, .hl .hljs-number, .hl .hljs-variable { color: #79c0ff; }
.hl .hljs-string { color: #a5d6ff; }
.hl .hljs-built_in, .hl .hljs-symbol { color: #ffa657; }
.hl .hljs-comment { color: #8b949e; }
`;

type Segment = {text: string; start: number; cont: boolean};

/** Soft wrap, like an editor with word wrap on: the code itself is untouched,
 *  a long line just continues on the next visual row, indented. */
export const wrapLine = (line: string, cols: number): Segment[] => {
  const indent = (line.match(/^\s*/) ?? [''])[0].length;
  const out: Segment[] = [];
  let rest = line, start = 0, first = true;
  for (;;) {
    const limit = first ? cols : cols - indent - 4;
    if (rest.length <= limit) break;
    let cut = rest.lastIndexOf(', ', limit - 1);
    cut = cut > 0 ? cut + 2 : rest.lastIndexOf(' ', limit);
    if (cut <= 0) cut = limit;
    out.push({text: rest.slice(0, cut).trimEnd(), start, cont: !first});
    start += cut; rest = rest.slice(cut); first = false;
  }
  out.push({text: rest, start, cont: !first});
  return out;
};

export type Mark = {line: number; col: number; len: number; tone: 'orange' | 'red'; at: number; note?: string};

export const CodeCard: React.FC<{
  file: string; tag?: string; from: number; lines: string[]; cols: number; size: number; frame: number;
  marks?: Mark[]; flag?: {line: number; at: number}; style?: React.CSSProperties;
}> = ({file, tag, from, lines, cols, size, frame, marks = [], flag, style}) => {
  const lineH = Math.round(size * 1.6);
  const gutter = String(from + lines.length).length + 1.5;
  const tones = {orange: {bd: C.accent, bg: 'rgba(249,115,22,0.16)'}, red: {bd: '#f87171', bg: 'rgba(239,68,68,0.22)'}};
  return (
    <div style={{borderRadius: 24, border: `2px solid ${C.border}`, background: C.surface, overflow: 'hidden',
      boxShadow: '0 24px 70px rgba(0,0,0,0.5)', ...style}}>
      <style>{HLJS_CSS}</style>
      {/* .chat-files-tabs with the active .chat-file-tab */}
      <div style={{display: 'flex', alignItems: 'flex-end', justifyContent: 'space-between', padding: '12px 16px 0'}}>
        <span style={{padding: '10px 18px', borderRadius: '12px 12px 0 0', background: C.codeBg, color: C.tabActive, fontFamily: F.mono, fontSize: 22}}>
          {file}
        </span>
        {tag && <span style={{padding: '0 8px 12px', fontFamily: F.sans, fontSize: 20, color: C.dim}}>{tag}</span>}
      </div>
      <div className="hl" style={{background: C.codeBg, padding: '16px 0', fontFamily: F.mono, fontSize: size, fontVariantLigatures: 'none'}}>
        {lines.map((line, i) => {
          const n = from + i;
          const flagP = flag && flag.line === n ? ramp(frame, flag.at, flag.at + 5) : 0;
          return wrapLine(line, cols).map((seg, k) => {
            const indent = seg.cont ? (line.match(/^\s*/) ?? [''])[0].length + 4 : 0;
            const segMarks = marks.filter((m) => m.line === n && m.col >= seg.start && m.col < seg.start + seg.text.length);
            return (
              <div key={`${i}-${k}`} style={{position: 'relative', display: 'flex', alignItems: 'center', height: lineH, whiteSpace: 'pre',
                background: flagP ? `rgba(239,68,68,${0.13 * flagP})` : undefined}}>
                {flagP > 0 && <span style={{position: 'absolute', left: 0, top: 0, bottom: 0, width: 6, background: '#ef4444', opacity: flagP}} />}
                <span style={{width: `${gutter}ch`, flexShrink: 0, paddingRight: '1.2ch', textAlign: 'right', color: '#4b5563'}}>
                  {seg.cont ? '' : n}
                </span>
                <span style={{position: 'relative'}}>
                  {' '.repeat(indent)}
                  <span dangerouslySetInnerHTML={{__html: hljs.highlight(seg.text, {language: 'lua', ignoreIllegals: true}).value || ' '}} />
                  {segMarks.map((m) => {
                    const p = ramp(frame, m.at, m.at + 6);
                    const t = tones[m.tone];
                    return (
                      <span key={m.col} style={{position: 'absolute', left: `calc(${indent + m.col - seg.start}ch - 6px)`,
                        width: `calc(${m.len}ch + 12px)`, top: -3, bottom: -3, borderRadius: 9, border: `3px solid ${t.bd}`,
                        background: t.bg, opacity: p, transform: `scale(${1.25 - 0.25 * p})`}} />
                    );
                  })}
                </span>
                {segMarks.filter((m) => m.note).map((m) => {
                  const p = ramp(frame, m.at + 2, m.at + 9);
                  return (
                    <span key={`n${m.col}`} style={{marginLeft: 22, fontFamily: F.sans, fontWeight: 600, fontSize: size * 0.95,
                      color: tones[m.tone].bd, opacity: p, transform: `translateX(${(1 - p) * 16}px)`}}>
                      ← {m.note}
                    </span>
                  );
                })}
              </div>
            );
          });
        })}
      </div>
    </div>
  );
};
