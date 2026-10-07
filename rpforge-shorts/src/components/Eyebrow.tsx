import React from 'react';
import {COLORS, FONTS} from '../theme';

/** Uppercase mono label with the orange square dot, as on the pricing page. */
export const Eyebrow: React.FC<{
  children: React.ReactNode;
  size?: number;
  color?: string;
  style?: React.CSSProperties;
}> = ({children, size = 30, color = COLORS.body, style}) => (
  <div
    style={{
      display: 'inline-flex',
      alignItems: 'center',
      gap: size * 0.55,
      fontFamily: FONTS.mono,
      fontSize: size,
      fontWeight: 600,
      letterSpacing: '0.14em',
      textTransform: 'uppercase',
      color,
      whiteSpace: 'nowrap',
      ...style,
    }}
  >
    <span
      style={{
        width: size * 0.4,
        height: size * 0.4,
        borderRadius: size * 0.09,
        background: COLORS.accent,
        flexShrink: 0,
      }}
    />
    {children}
  </div>
);
