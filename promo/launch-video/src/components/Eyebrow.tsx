import React from 'react';
import {C, FONT} from '../brand';
import {Token} from './Token';

/** "● PRICING" — monospace, uppercase, with the orange square dot. */
export const Eyebrow: React.FC<{
  children: React.ReactNode;
  size?: number;
  color?: string;
  dot?: number; // 0..1 — the dot can land on its own beat
  style?: React.CSSProperties;
}> = ({children, size = 30, color = C.body, dot = 1, style}) => (
  <div
    style={{
      display: 'flex',
      alignItems: 'center',
      gap: size * 0.55,
      fontFamily: FONT.mono,
      fontWeight: 500,
      fontSize: size,
      letterSpacing: '0.12em',
      textTransform: 'uppercase',
      color,
      lineHeight: 1,
      whiteSpace: 'nowrap',
      ...style,
    }}
  >
    <Token size={size * 0.46} style={{transform: `scale(${dot})`}} />
    <span>{children}</span>
  </div>
);
