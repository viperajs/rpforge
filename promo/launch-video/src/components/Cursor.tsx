import React from 'react';

/** A plain arrow pointer. `press` (0..1) squeezes it on the click. */
export const Cursor: React.FC<{x: number; y: number; size?: number; press?: number; opacity?: number}> = ({
  x,
  y,
  size = 64,
  press = 0,
  opacity = 1,
}) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 24 24"
    style={{
      position: 'absolute',
      left: x,
      top: y,
      opacity,
      transform: `scale(${1 - 0.14 * press})`,
      transformOrigin: '12% 8%',
      overflow: 'visible',
    }}
  >
    <path
      d="M4.2 2.6 L4.2 19.4 L8.7 15.3 L11.6 21.6 L14.5 20.3 L11.7 14.1 L17.8 13.7 Z"
      fill="#ffffff"
      stroke="#0b0b0d"
      strokeWidth={1.3}
      strokeLinejoin="round"
    />
  </svg>
);
