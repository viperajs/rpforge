import React from 'react';
import {COLORS, FONTS} from '../theme';
import {Icon} from './Icon';

/** The launch-bonus line with a gift icon. Text before the first ":" is bold. */
export const BonusBadge: React.FC<{
  text: string;
  variant: 'soft' | 'solid';
  size?: number;
  style?: React.CSSProperties;
}> = ({text, variant, size = 38, style}) => {
  const colon = text.indexOf(':');
  const head = colon > 0 ? text.slice(0, colon + 1) : '';
  const rest = colon > 0 ? text.slice(colon + 1) : text;
  const solid = variant === 'solid';
  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: size * 0.6,
        padding: `${size * 0.62}px ${size * 0.8}px`,
        borderRadius: size * 0.62,
        background: solid ? COLORS.accent : COLORS.accentSoft,
        border: solid ? 'none' : `2px solid ${COLORS.accentLine}`,
        color: solid ? COLORS.bg : COLORS.heading,
        ...style,
      }}
    >
      <Icon name="gift" size={size * 1.4} color={solid ? COLORS.bg : COLORS.accent} strokeWidth={2} />
      <div style={{fontFamily: FONTS.body, fontSize: size, lineHeight: 1.25, fontWeight: 500, textWrap: 'balance'}}>
        {head && <span style={{fontWeight: 800}}>{head}</span>}
        {rest}
      </div>
    </div>
  );
};
