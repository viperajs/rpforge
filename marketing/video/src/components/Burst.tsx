import React from 'react';
import { interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { C } from '../theme';

/** An accent ring that expands from a point and fades: the impact of a cut. */
export const Shockwave: React.FC<{ at: number; cx: number; cy: number; size?: number; color?: string }> = ({ at, cx, cy, size = 900, color = C.accent }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (frame < at) return null;
  const s = spring({ frame: frame - at, fps, durationInFrames: 16, config: { damping: 30, stiffness: 90 } });
  const scale = interpolate(s, [0, 1], [0.15, 1]);
  const opacity = interpolate(s, [0, 0.15, 1], [0, 0.9, 0]);
  return (
    <div style={{
      position: 'absolute', left: cx - size / 2, top: cy - size / 2, width: size, height: size, borderRadius: 999,
      border: `${Math.max(2, 10 * (1 - s))}px solid ${color}`, opacity, transform: `scale(${scale})`,
      boxShadow: `0 0 ${60 * (1 - s)}px ${color}`, pointerEvents: 'none',
    }} />
  );
};

const seeded = (i: number) => {
  const x = Math.sin(i * 12.9898 + 78.233) * 43758.5453;
  return x - Math.floor(x);
};

/** Sparks flying out from a point on a cut, deterministic per index. */
export const Particles: React.FC<{ at: number; cx: number; cy: number; count?: number; radius?: number }> = ({ at, cx, cy, count = 26, radius = 620 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (frame < at || frame > at + 30) return null;
  const s = spring({ frame: frame - at, fps, durationInFrames: 26, config: { damping: 24, stiffness: 70 } });
  const colors = [C.accent, C.accent2, C.text, C.accent, C.warn];
  return (
    <div style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }}>
      {Array.from({ length: count }, (_, i) => {
        const a = (i / count) * Math.PI * 2 + seeded(i) * 0.5;
        const r = radius * (0.55 + seeded(i + 99) * 0.45) * s;
        const size = 6 + seeded(i + 7) * 12;
        return (
          <div key={i} style={{
            position: 'absolute', left: cx + Math.cos(a) * r - size / 2, top: cy + Math.sin(a) * r - size / 2,
            width: size, height: size * (0.5 + 0.5 * (1 - s)), borderRadius: 999, background: colors[i % colors.length],
            opacity: interpolate(s, [0, 0.1, 1], [0, 1, 0]), transform: `rotate(${(a * 180) / Math.PI}deg)`,
            boxShadow: `0 0 12px ${colors[i % colors.length]}`,
          }} />
        );
      })}
    </div>
  );
};

/** Thin speed streaks that slide across on a cut. */
export const Streaks: React.FC<{ at: number; width: number; height: number }> = ({ at, width, height }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (frame < at || frame > at + 22) return null;
  const s = spring({ frame: frame - at, fps, durationInFrames: 22, config: { damping: 40, stiffness: 120 } });
  return (
    <div style={{ position: 'absolute', inset: 0, pointerEvents: 'none', overflow: 'hidden' }}>
      {Array.from({ length: 9 }, (_, i) => {
        const y = (seeded(i + 31) * 0.9 + 0.05) * height;
        const len = 200 + seeded(i + 3) * 500;
        const x = interpolate(s, [0, 1], [-len, width + len]) * (i % 2 ? 1 : -1) + (i % 2 ? 0 : width);
        return (
          <div key={i} style={{
            position: 'absolute', left: x, top: y, width: len, height: 2 + seeded(i) * 3, borderRadius: 999,
            background: `linear-gradient(90deg, transparent, ${i % 3 ? C.accent : C.text}, transparent)`,
            opacity: interpolate(s, [0, 0.2, 1], [0, 0.7, 0]),
          }} />
        );
      })}
    </div>
  );
};
