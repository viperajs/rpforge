import React from 'react';
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { C, F } from './theme';

export const clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const;

// 0 → 1 with a quick, settled spring starting at `delay` frames.
export function useIn(delay = 0, damping = 18, stiffness = 170): number {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return spring({ frame: frame - delay, fps, config: { damping, stiffness, mass: 0.6 } });
}

// Rises in from 24 px below, fading, starting at `delay`.
export const Rise: React.FC<{ delay?: number; dist?: number; style?: React.CSSProperties; children: React.ReactNode }> = ({ delay = 0, dist = 24, style, children }) => {
  const k = useIn(delay);
  return <div style={{ opacity: Math.min(1, k * 1.4), transform: `translateY(${(1 - k) * dist}px)`, ...style }}>{children}</div>;
};

// Dark night backdrop: a slow drifting glow in the scene's accent, a second cool one, a faint grid.
export const Backdrop: React.FC<{ accent: string; second?: string }> = ({ accent, second = '#3a2ea8' }) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const dx = Math.sin(frame / 90) * 6, dy = Math.cos(frame / 110) * 5;
  return (
    <AbsoluteFill style={{ background: C.bg }}>
      <AbsoluteFill style={{ background: `radial-gradient(${width * 0.75}px ${height * 0.6}px at ${20 + dx}% ${110 + dy}%, ${accent}38, transparent 65%)` }} />
      <AbsoluteFill style={{ background: `radial-gradient(${width * 0.7}px ${height * 0.6}px at ${85 - dx}% ${-10 - dy}%, ${second}44, transparent 62%)` }} />
      <AbsoluteFill style={{ opacity: 0.35, backgroundImage: 'linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px)',
        backgroundSize: '64px 64px', maskImage: 'radial-gradient(ellipse at 50% 40%, black 30%, transparent 75%)' }} />
    </AbsoluteFill>
  );
};

export const Pill: React.FC<{ text: string; color: string; size?: number; style?: React.CSSProperties }> = ({ text, color, size = 28, style }) => (
  <div style={{ display: 'inline-flex', alignItems: 'center', gap: size * 0.5, padding: `${size * 0.42}px ${size * 0.8}px`, borderRadius: 999,
    border: `2px solid ${color}88`, background: `${color}1f`, fontFamily: F.display, fontWeight: 800, fontSize: size, letterSpacing: size * 0.08,
    color: C.text, textTransform: 'uppercase', whiteSpace: 'nowrap', ...style }}>
    <span style={{ width: size * 0.45, height: size * 0.45, borderRadius: 99, background: color, boxShadow: `0 0 ${size * 0.6}px ${color}` }} />
    {text}
  </div>
);

export const Mark: React.FC<{ ok: boolean; size: number }> = ({ ok, size }) => {
  const col = ok ? C.cyan : C.red;
  return (
    <svg width={size} height={size} viewBox="0 0 100 100" style={{ display: 'block' }}>
      <circle cx="50" cy="50" r="46" fill={`${col}22`} stroke={col} strokeWidth="5" />
      {ok
        ? <path d="M29 52 L44 66 L72 36" fill="none" stroke={col} strokeWidth="9" strokeLinecap="round" strokeLinejoin="round" />
        : <path d="M33 33 L67 67 M67 33 L33 67" fill="none" stroke={col} strokeWidth="9" strokeLinecap="round" />}
    </svg>
  );
};

// A brief flash on a hard cut.
export const CutFlash: React.FC<{ color?: string; at?: number }> = ({ color = '#ffffff', at = 0 }) => {
  const frame = useCurrentFrame();
  const a = interpolate(frame - at, [0, 1, 7], [0.0, 0.22, 0], clamp);
  return a > 0 ? <AbsoluteFill style={{ background: color, opacity: a, pointerEvents: 'none' }} /> : null;
};
