import React from 'react';
import { interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { C, F } from '../theme';

/** A pill that pops in at `at` (frames) with a 6–10 frame spring. */
export const Chip: React.FC<{
  at: number; color?: string; children: React.ReactNode; size?: number; style?: React.CSSProperties; mono?: boolean;
}> = ({ at, color = C.accent, children, size = 30, style, mono = false }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const s = spring({ frame: frame - at, fps, durationInFrames: 9, config: { damping: 13, stiffness: 210, mass: 0.6 } });
  if (frame < at) return null;
  return (
    <div style={{
      display: 'inline-flex', alignItems: 'center', gap: size * 0.3,
      padding: `${size * 0.32}px ${size * 0.7}px`, borderRadius: 999,
      border: `2px solid ${color}`, color, background: 'rgba(13,13,19,0.82)',
      fontFamily: mono ? F.mono : F.display, fontWeight: mono ? 600 : 700, fontSize: size, letterSpacing: mono ? 0 : '-0.01em',
      boxShadow: `0 0 28px ${color}55, 0 14px 40px rgba(0,0,0,0.5)`,
      transform: `scale(${interpolate(s, [0, 1], [0.6, 1])})`, opacity: s,
      whiteSpace: 'nowrap',
      ...style,
    }}>
      {children}
    </div>
  );
};
