import React from 'react';
import {EASE, progress} from '../lib/motion';

/**
 * Text that rises into place through its own line mask, one character (or
 * word) at a time. Each piece travels from below the mask with a slight
 * lean, landing upright.
 */
export const RiseText: React.FC<{
  text: string;
  frame: number;
  start: number;
  duration?: number; // frames per piece
  stagger?: number; // frames between pieces
  by?: 'char' | 'word';
  style?: React.CSSProperties;
  pieceStyle?: (index: number) => React.CSSProperties;
}> = ({text, frame, start, duration = 14, stagger = 1.2, by = 'char', style, pieceStyle}) => {
  const pieces = by === 'char' ? Array.from(text) : text.split(/(\s+)/);
  let visible = 0;
  return (
    <div
      style={{
        display: 'flex',
        whiteSpace: 'pre',
        // Room for descenders and the lean, without moving the baseline.
        padding: '0.08em 0.06em 0.26em',
        margin: '-0.08em -0.06em -0.26em',
        overflow: 'hidden',
        ...style,
      }}
    >
      {pieces.map((p, i) => {
        const isSpace = /^\s+$/.test(p);
        const k = isSpace ? visible : visible++;
        const t = EASE.out(progress(frame, start + k * stagger, start + k * stagger + duration));
        if (isSpace) return <span key={i} style={{display: 'inline-block', width: `${0.27 * p.length}em`}} />;
        return (
          <span
            key={i}
            style={{
              display: 'inline-block',
              transform: `translateY(${(1 - t) * 112}%) rotate(${(1 - t) * 7}deg)`,
              transformOrigin: '0% 100%',
              ...pieceStyle?.(k),
            }}
          >
            {p}
          </span>
        );
      })}
    </div>
  );
};
