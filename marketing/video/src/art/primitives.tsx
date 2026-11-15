/**
 * Flat vector pieces shared by the scenes: the heat colour ramp, the sword,
 * sparks and embers. Shapes and soft gradients only — no strokes, no
 * outlines. Everything is a pure function of time; particle randomness comes
 * from remotion's seeded random().
 */
import { Easing, interpolate, interpolateColors, random } from 'remotion';
import { C } from '../brand';

export const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const prog = (t: number, a: number, b: number) => clamp((t - a) / (b - a));
export const lerp = (a: number, b: number, p: number) => a + (b - a) * p;
export const ease = Easing.bezier(0.45, 0, 0.2, 1);       // smooth in-out
export const easeOut = Easing.bezier(0.16, 1, 0.3, 1);     // fast start, long settle
export const easeIn = Easing.bezier(0.55, 0, 0.9, 0.3);
/** 1 at t0, then decays. */
export const bump = (t: number, t0: number, rate = 8) => (t < t0 ? 0 : Math.exp(-(t - t0) * rate));
/** Smooth value noise in -1..1 for flicker and drift. */
export function noise(t: number, seed: number) {
  const i = Math.floor(t), f = t - i, u = f * f * (3 - 2 * f);
  return lerp(random(`n${seed}-${i}`), random(`n${seed}-${i + 1}`), u) * 2 - 1;
}

/** Steel by temperature: grey → dull red → orange → yellow-orange (heat 0..1). */
export const heatColor = (heat: number, light = false) =>
  interpolateColors(heat, [0, 0.35, 0.72, 1], light
    ? ['#c4cad3', '#b04a2e', '#ff9a4d', '#ffd29a']
    : ['#8b94a3', '#7f1d1d', '#f97316', '#ffb347']);
/** Then quenched: whatever it was → cold steel-blue (cold 0..1). */
export const steelColor = (heat: number, cold: number, light = false) =>
  interpolateColors(cold, [0, 1], [heatColor(heat, light), light ? '#a9c8e0' : '#55809f']);

/**
 * The sword, pointing up, origin where the blade meets the guard.
 * Two-tone blade (the bevel), a fuller, guard, wrapped grip and pommel.
 */
export const Sword: React.FC<{ heat: number; cold: number; id: string; glow?: number }> = ({ heat, cold, id, glow = heat }) => {
  const L = steelColor(heat, cold, true), R = steelColor(heat, cold), core = steelColor(heat * 0.8, cold);
  const blade = 'M0 -660 L66 -530 L66 0 L-66 0 L-66 -530 Z';
  return (
    <g>
      <defs>
        <filter id={`${id}-blur`} x="-100%" y="-30%" width="300%" height="160%"><feGaussianBlur stdDeviation="26" /></filter>
        <linearGradient id={`${id}-l`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={L} /><stop offset="1" stopColor={L} stopOpacity={0.88} /></linearGradient>
      </defs>
      {glow > 0.01 && <path d={blade} fill={C.accent} opacity={0.75 * glow} filter={`url(#${id}-blur)`} />}
      <path d="M0 -660 L0 0 L66 0 L66 -530 Z" fill={R} />
      <path d="M0 -660 L0 0 L-66 0 L-66 -530 Z" fill={`url(#${id}-l)`} />
      <rect x={-7} y={-500} width={14} height={470} rx={7} fill={core} opacity={0.55} />
      <rect x={-158} y={0} width={316} height={38} rx={19} fill="#4b4f58" />
      <rect x={-158} y={0} width={316} height={14} rx={7} fill="#6b7080" />
      <rect x={-28} y={38} width={56} height={190} rx={14} fill="#6b3f22" />
      {[0, 1, 2, 3, 4].map(k => <rect key={k} x={-28} y={52 + k * 36} width={56} height={12} rx={6} fill="#4f2e18" />)}
      <circle cx={0} cy={262} r={40} fill="#4b4f58" />
      <circle cx={-10} cy={250} r={16} fill="#6b7080" />
    </g>
  );
};

/** A burst of sparks from (x, y) at t0: streaks flying out and falling. */
export const Sparks: React.FC<{ t: number; t0: number; x: number; y: number; n?: number; seed: string; spread?: number; speed?: number; life?: number }> =
  ({ t, t0, x, y, n = 26, seed, spread = Math.PI * 0.9, speed = 900, life = 0.75 }) => {
    const dt = t - t0;
    if (dt < 0 || dt > life * 1.6) return null;
    const out = [];
    for (let i = 0; i < n; i++) {
      const r = (k: string) => random(`${seed}-${i}-${k}`);
      const a = -Math.PI / 2 + (r('a') - 0.5) * spread * 2, v = speed * (0.35 + 0.9 * r('v')), l = life * (0.5 + 0.7 * r('l'));
      const p = dt / l;
      if (p >= 1) continue;
      const g = 1500, vx = Math.cos(a) * v, vy = Math.sin(a) * v + g * dt;
      const px = x + Math.cos(a) * v * dt, py = y + Math.sin(a) * v * dt + 0.5 * g * dt * dt;
      const ang = (Math.atan2(vy, vx) * 180) / Math.PI, len = 10 + 26 * (1 - p) * r('s');
      out.push(<ellipse key={i} cx={px} cy={py} rx={len} ry={2.6 + 1.6 * (1 - p)} transform={`rotate(${ang} ${px} ${py})`}
        fill={interpolateColors(p, [0, 0.4, 1], ['#fff3c4', '#ffb347', '#f97316'])} opacity={1 - p * p} />);
    }
    return <g style={{ mixBlendMode: 'screen' }}>{out}</g>;
  };

/** Embers drifting up from a band (x0..x1 at y), always on. */
export const Embers: React.FC<{ t: number; x0: number; x1: number; y: number; n?: number; rise?: number; seed: string; strength?: number }> =
  ({ t, x0, x1, y, n = 22, rise = 520, seed, strength = 1 }) => {
    const out = [];
    for (let i = 0; i < n; i++) {
      const r = (k: string) => random(`${seed}-${i}-${k}`);
      const period = 1.6 + 1.6 * r('p'), ph = ((t + r('o') * period) % period) / period;
      const px = lerp(x0, x1, r('x')) + 40 * noise(t * 0.8 + i, i), py = y - rise * ph * (0.7 + 0.5 * r('h'));
      out.push(<circle key={i} cx={px} cy={py} r={2 + 4 * r('r') * (1 - ph)} fill={i % 3 ? C.ember : C.accent}
        opacity={strength * Math.sin(Math.PI * ph) * (0.5 + 0.5 * r('a'))} />);
    }
    return <g style={{ mixBlendMode: 'screen' }}>{out}</g>;
  };

export { interpolate, interpolateColors };
