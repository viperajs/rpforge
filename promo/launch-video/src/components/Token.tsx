import React from 'react';
import {C} from '../brand';

/**
 * The credit. The pricing page's eyebrow dot — an orange rounded square —
 * promoted to the piece's one recurring object: the hook's full stop, the
 * price tag on the button, the cost pips, and the 50 credits in the pack.
 */
export const Token: React.FC<{
  size: number;
  color?: string;
  style?: React.CSSProperties;
}> = ({size, color = C.accent, style}) => (
  <div
    style={{
      width: size,
      height: size,
      borderRadius: size * 0.3,
      background: color,
      flexShrink: 0,
      ...style,
    }}
  />
);
