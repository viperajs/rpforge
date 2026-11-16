/**
 * Seeded bubbles: each rises from a source with a wobble, loops on its own
 * period, and fades near the top of its climb. Soft gradient discs with a
 * glint — no outlines. `drift` moves the whole field (a camera rising past it).
 */
import { random } from 'remotion';

export type BubbleField = {
  t: number; seed: string; n: number;
  x0: number; x1: number; y: number; rise: number;   // spawn band and how far they climb
  r0?: number; r1?: number; speed?: number;           // radius range, units a second
  drift?: number; opacity?: number; from?: number;    // field offset in y, overall opacity, start time
};

export const BubbleDefs: React.FC<{ id: string }> = ({ id }) => (
  <defs>
    <radialGradient id={`${id}-bub`} cx="0.38" cy="0.35" r="0.65">
      <stop offset="0" stopColor="#ffffff" stopOpacity={0.75} />
      <stop offset="0.45" stopColor="#bfe6ff" stopOpacity={0.28} />
      <stop offset="1" stopColor="#7cc4f0" stopOpacity={0.12} />
    </radialGradient>
  </defs>
);

export const Bubbles: React.FC<BubbleField & { id: string }> = ({ id, t, seed, n, x0, x1, y, rise, r0 = 4, r1 = 14, speed = 260, drift = 0, opacity = 1, from = -99 }) => {
  if (t < from) return null;
  const out = [];
  for (let i = 0; i < n; i++) {
    const r = (k: string) => random(`${seed}-${i}-${k}`);
    const v = speed * (0.7 + 0.6 * r('v')), period = rise / v, life = (t - from) + r('o') * period;
    if (t - from < r('d') * 0.35 * period) continue; // stagger the first wave
    const p = (life % period) / period;
    const rad = r0 + (r1 - r0) * r('r');
    const px = x0 + (x1 - x0) * r('x') + 14 * Math.sin((t * (2 + 2 * r('w')) + r('p') * 6.28)) * (0.4 + p);
    const py = y - rise * p + drift;
    const a = opacity * Math.min(1, p * 6) * (1 - p * p);
    out.push(<circle key={i} cx={px} cy={py} r={rad * (0.8 + 0.4 * p)} fill={`url(#${id}-bub)`} opacity={a} />);
    out.push(<circle key={`g${i}`} cx={px - rad * 0.35} cy={py - rad * 0.35} r={Math.max(1, rad * 0.22)} fill="#ffffff" opacity={a * 0.8} />);
  }
  return <g>{out}</g>;
};
