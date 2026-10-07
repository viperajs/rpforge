import React from 'react';
import {FONTS} from '../theme';

/** Height of one digit cell, relative to the font size. */
const CELL = 1.04;

const fade = 'linear-gradient(to bottom, transparent 0%, #000 16%, #000 84%, transparent 100%)';

const Strip: React.FC<{pos: number; count: number; size: number; color: string}> = ({pos, count, size, color}) => {
  const h = size * CELL;
  return (
    <div style={{height: h, overflow: 'hidden', maskImage: fade, WebkitMaskImage: fade}}>
      <div style={{transform: `translateY(${-pos * h}px)`}}>
        {Array.from({length: count}, (_, k) => (
          <div
            key={k}
            style={{
              height: h,
              lineHeight: `${h}px`,
              textAlign: 'center',
              fontFamily: FONTS.display,
              fontWeight: 800,
              fontSize: size,
              color,
              fontVariantNumeric: 'tabular-nums',
            }}
          >
            {k % 10}
          </div>
        ))}
      </div>
    </div>
  );
};

/**
 * A slot-machine counter: each digit rolls through `spins` full turns and
 * lands on the value. `t` is a 0 → 1 spring (its overshoot shows as a bounce).
 */
export const Odometer: React.FC<{value: number; t: number; size: number; color: string; spins?: number}> = ({
  value,
  t,
  size,
  color,
  spins = 1,
}) => (
  <div style={{display: 'flex'}}>
    {String(value)
      .split('')
      .map(Number)
      .map((digit, i) => {
        const target = spins * 10 + digit;
        return <Strip key={i} pos={Math.max(0, t) * target} count={target + 2} size={size} color={color} />;
      })}
  </div>
);

/** Digits spinning without landing (for the row that ends in FREE). */
export const SpinningDigit: React.FC<{pos: number; size: number; color: string}> = ({pos, size, color}) => (
  <Strip pos={pos % 10} count={12} size={size} color={color} />
);
