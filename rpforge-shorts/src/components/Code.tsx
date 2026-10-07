import React from 'react';
import {TOKEN_COLORS, tokenizeLine} from '../lib/lua';
import {COLORS, FONTS} from '../theme';

const Caret: React.FC<{size: number; color: string; visible: boolean}> = ({size, color, visible}) => (
  <span
    style={{
      display: 'inline-block',
      width: size * 0.56,
      height: size * 1.12,
      marginLeft: 2,
      verticalAlign: 'text-bottom',
      background: color,
      opacity: visible ? 1 : 0,
    }}
  />
);

/** One highlighted line, cut after `chars` characters. */
export const CodeLine: React.FC<{line: string; chars?: number}> = ({line, chars = Infinity}) => {
  let left = chars;
  const parts: React.ReactNode[] = [];
  for (const [i, tok] of tokenizeLine(line).entries()) {
    if (left <= 0) break;
    const text = tok.text.slice(0, left);
    left -= tok.text.length;
    parts.push(
      <span key={i} style={{color: TOKEN_COLORS[tok.kind]}}>
        {text}
      </span>,
    );
  }
  return <>{parts}</>;
};

/**
 * Code typed out character by character. Lines past the caret are not drawn.
 * `scrollTo` (in lines, fractional) shifts the block up so the typing line
 * stays put while the code scrolls.
 */
export const TypedCode: React.FC<{
  code: string;
  chars: number;
  fontSize: number;
  lineHeight?: number;
  lineNumbers?: boolean;
  caret?: boolean;
  caretOn?: boolean;
  scrollTo?: number;
  style?: React.CSSProperties;
}> = ({code, chars, fontSize, lineHeight = 1.6, lineNumbers = true, caret = true, caretOn = true, scrollTo = 0, style}) => {
  const all = code.split('\n');
  const rows: React.ReactNode[] = [];
  let start = 0;
  for (const [i, line] of all.entries()) {
    if (start > chars) break;
    const visible = chars - start;
    const typing = visible <= line.length;
    rows.push(
      <div key={i} style={{display: 'flex', height: fontSize * lineHeight, alignItems: 'center', whiteSpace: 'pre'}}>
        {lineNumbers && (
          <span style={{width: fontSize * 2.2, flexShrink: 0, color: COLORS.faint, textAlign: 'right', marginRight: fontSize * 1.1}}>
            {i + 1}
          </span>
        )}
        <CodeLine line={line} chars={visible} />
        {caret && typing && <Caret size={fontSize} color={COLORS.accent} visible={caretOn} />}
      </div>,
    );
    start += line.length + 1;
  }
  return (
    <div
      style={{
        fontFamily: FONTS.mono,
        fontSize,
        transform: `translateY(${-scrollTo * fontSize * lineHeight}px)`,
        ...style,
      }}
    >
      {rows}
    </div>
  );
};

/** Code that streams in whole lines at a time; `shown` is fractional so the
 *  newest line fades in. */
export const StreamedCode: React.FC<{
  code: string;
  shown: number;
  fontSize: number;
  lineHeight?: number;
  lineNumbers?: boolean;
}> = ({code, shown, fontSize, lineHeight = 1.62, lineNumbers = true}) => (
  <div style={{fontFamily: FONTS.mono, fontSize}}>
    {code.split('\n').map((line, i) => {
      const a = Math.max(0, Math.min(1, shown - i));
      return (
        <div
          key={i}
          style={{
            display: 'flex',
            height: fontSize * lineHeight,
            alignItems: 'center',
            whiteSpace: 'pre',
            opacity: a,
            transform: `translateX(${(1 - a) * 14}px)`,
          }}
        >
          {lineNumbers && (
            <span style={{width: fontSize * 1.6, flexShrink: 0, color: COLORS.faint, textAlign: 'right', marginRight: fontSize * 0.9}}>
              {i + 1}
            </span>
          )}
          <CodeLine line={line} />
        </div>
      );
    })}
  </div>
);
