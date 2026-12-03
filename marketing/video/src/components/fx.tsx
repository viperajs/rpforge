// Shared effects: directional motion blur, sparks, the backdrop, stamps.
import { useId, type CSSProperties, type ReactNode } from 'react';
import { clamp, decay, lerp, noise, rand, seg, spring, type Vec } from '../lib/math';
import { C, H, W } from '../theme';

/** Blurs its children along x and y by the given pixels: motion blur for a
 * layer that moves fast in one direction. */
export function DirBlur({ x = 0, y = 0, children, style }: { x?: number; y?: number; children: ReactNode; style?: CSSProperties }) {
  const id = useId().replace(/[^a-zA-Z0-9]/g, '');
  const bx = Math.min(90, Math.abs(x));
  const by = Math.min(90, Math.abs(y));
  const on = bx > 0.6 || by > 0.6;
  return (
    <div style={{ position: 'absolute', inset: 0, filter: on ? `url(#${id})` : undefined, ...style }}>
      {on && (
        <svg width={0} height={0} style={{ position: 'absolute' }}>
          <filter id={id} x="-10%" y="-10%" width="120%" height="120%" colorInterpolationFilters="sRGB">
            <feGaussianBlur stdDeviation={`${bx} ${by}`} />
          </filter>
        </svg>
      )}
      {children}
    </div>
  );
}

export type Burst = { f: number; at: Vec; power?: number; seed?: number; count?: number; dir?: number; spread?: number; color?: 'fire' | 'green' | 'red' | 'blue'; gravity?: number };
const RAMPS = {
  fire: ['#fff7d6', '#fdba74', '#f97316', '#ef4444'],
  green: ['#ecfdf5', '#a7f3d0', '#34d399', '#059669'],
  red: ['#fff1f2', '#fca5a5', '#ef4444', '#b91c1c'],
  blue: ['#eff6ff', '#bfdbfe', '#60a5fa', '#2563eb'],
};
/** Sparks: every particle is a streak from where it was to where it is. */
export function Sparks({ f, bursts }: { f: number; bursts: Burst[] }) {
  const id = useId().replace(/[^a-zA-Z0-9]/g, '');
  const lines: ReactNode[] = [];
  const flashes: ReactNode[] = [];
  bursts.forEach((b, bi) => {
    const t = f - b.f;
    if (t < 0 || t > 34) return;
    const power = b.power ?? 1;
    const n = b.count ?? Math.round(38 * power);
    const seed = b.seed ?? bi * 97 + 11;
    const ramp = RAMPS[b.color ?? 'fire'];
    const g = b.gravity ?? 1.15;
    for (let i = 0; i < n; i++) {
      const life = 9 + rand(i, seed) * 20;
      if (t > life) continue;
      const ang = (b.dir ?? -Math.PI / 2) + (rand(i, seed + 1) - 0.5) * (b.spread ?? Math.PI * 1.7);
      const speed = (12 + rand(i, seed + 2) ** 1.6 * 44) * power;
      const drag = 0.86 + rand(i, seed + 3) * 0.07;
      const pos = (tt: number): Vec => {
        const k = (1 - drag ** tt) / (1 - drag);
        return [b.at[0] + Math.cos(ang) * speed * k, b.at[1] + Math.sin(ang) * speed * k + 0.5 * g * tt * tt];
      };
      const p1 = pos(t);
      const p0 = pos(Math.max(0, t - 0.95));
      const age = t / life;
      lines.push(
        <line
          key={`${bi}-${i}`} x1={p0[0]} y1={p0[1]} x2={p1[0]} y2={p1[1]}
          stroke={ramp[Math.min(3, Math.floor(age * 4))]} strokeWidth={(1.6 + rand(i, seed + 4) * 4.2) * (1 - age * 0.6)}
          strokeLinecap="round" opacity={(1 - age) ** 1.3}
        />,
      );
    }
    if (t < 9) {
      const k = t / 9;
      flashes.push(
        <g key={`fl${bi}`}>
          <circle cx={b.at[0]} cy={b.at[1]} r={(40 + 200 * k) * power} fill={ramp[1]} opacity={0.5 * (1 - k) ** 2} filter={`url(#${id}glow)`} />
          <circle cx={b.at[0]} cy={b.at[1]} r={(30 + 250 * Math.sqrt(k)) * power} fill="none" stroke={ramp[0]} strokeWidth={8 * (1 - k)} opacity={0.75 * (1 - k)} />
        </g>,
      );
    }
  });
  if (!lines.length && !flashes.length) return null;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} style={{ position: 'absolute', inset: 0, overflow: 'visible', mixBlendMode: 'screen' }}>
      <defs>
        <filter id={`${id}glow`} x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="22" /></filter>
        <filter id={`${id}sp`} x="-20%" y="-20%" width="140%" height="140%">
          <feGaussianBlur stdDeviation="4" result="b" />
          <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
        </filter>
      </defs>
      {flashes}
      <g filter={`url(#${id}sp)`}>{lines}</g>
    </svg>
  );
}

/** A round green check that stamps in. */
export function CheckStamp({ f, at, r = 64, start }: { f: number; at: Vec; r?: number; start: number }) {
  const t = f - start;
  if (t < 0) return null;
  const s = spring(t, 13, 0.42);
  const draw = seg(t, 1, 7);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} style={{ position: 'absolute', inset: 0, overflow: 'visible' }}>
      <g transform={`translate(${at[0]} ${at[1]}) scale(${lerp(0.2, 1, s)}) rotate(${(1 - s) * -24})`}>
        <circle r={r + 18} fill={C.ok} opacity={0.18 + 0.2 * decay(t, 5)} />
        <circle r={r} fill="#062a1e" stroke={C.ok} strokeWidth={8} />
        <path d={`M${-r * 0.42} ${r * 0.02} L${-r * 0.1} ${r * 0.34} L${r * 0.46} ${-r * 0.3}`} fill="none" stroke={C.ok} strokeWidth={13} strokeLinecap="round" strokeLinejoin="round" pathLength={1} strokeDasharray={1} strokeDashoffset={1 - draw} />
      </g>
    </svg>
  );
}

const EMBERS = Array.from({ length: 46 }, (_, i) => ({
  x: rand(i, 31) * W,
  y: rand(i, 32) * H,
  depth: 0.25 + rand(i, 33) * 0.95,       // 0.25 far .. 1.2 near
  size: 2 + rand(i, 34) * 5,
  phase: rand(i, 35) * 100,
}));

/** The wall behind everything: the site's dark ground, its faint grid, warm
 * light and drifting embers at three depths. `tint` is the scene's colour. */
export function Backdrop({ f, tint, cam }: { f: number; tint: string; cam: Vec }) {
  return (
    <div style={{ position: 'absolute', inset: 0, background: C.bg, overflow: 'hidden' }}>
      <div style={{
        position: 'absolute', inset: -120,
        backgroundImage: 'linear-gradient(rgba(255,255,255,0.045) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.045) 1px, transparent 1px)',
        backgroundSize: '72px 72px',
        backgroundPosition: `${cam[0] * 0.25}px ${cam[1] * 0.25 - f * 0.35}px`,
        maskImage: 'radial-gradient(ellipse 75% 60% at 50% 45%, #000 30%, transparent 100%)',
        WebkitMaskImage: 'radial-gradient(ellipse 75% 60% at 50% 45%, #000 30%, transparent 100%)',
      }} />
      <div style={{
        position: 'absolute', inset: 0,
        background: `radial-gradient(900px 760px at ${86 + cam[0] * 0.01}% 16%, ${tint}55, transparent 70%), radial-gradient(1000px 900px at 8% 88%, ${tint}30, transparent 72%), radial-gradient(700px 520px at 50% 52%, ${tint}14, transparent 70%)`,
      }} />
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
        <defs>
          <filter id="ember-far"><feGaussianBlur stdDeviation="1.2" /></filter>
          <filter id="ember-near" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="5" /></filter>
        </defs>
        {EMBERS.map((e, i) => {
          const y = (((e.y - f * (1.6 + e.depth * 3.2)) % (H + 80)) + H + 80) % (H + 80) - 40;
          const x = e.x + Math.sin((f + e.phase) * 0.035) * 26 * e.depth + cam[0] * e.depth * 0.6;
          const tw = 0.45 + 0.55 * (0.5 + 0.5 * noise(f * 0.09 + e.phase, i));
          const near = e.depth > 0.95;
          return (
            <circle
              key={i} cx={x} cy={y + cam[1] * e.depth * 0.6} r={e.size * e.depth * (near ? 1.8 : 1)}
              fill={near ? '#fdba74' : '#f97316'} opacity={(near ? 0.3 : 0.55) * tw * clamp(e.depth)}
              filter={near ? 'url(#ember-near)' : 'url(#ember-far)'}
            />
          );
        })}
      </svg>
    </div>
  );
}

/** Lens: vignette and film grain over the whole frame. */
export function Lens({ f }: { f: number }) {
  return (
    <>
      <div style={{ position: 'absolute', inset: 0, background: 'radial-gradient(ellipse 78% 62% at 50% 46%, transparent 55%, rgba(0,0,0,0.55) 100%)', pointerEvents: 'none' }} />
      <svg width={W} height={H} viewBox={`0 0 ${W / 2} ${H / 2}`} style={{ position: 'absolute', inset: 0, opacity: 0.085, mixBlendMode: 'overlay' }}>
        <filter id="grain"><feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="1" seed={Math.floor(f) % 97} /><feColorMatrix type="saturate" values="0" /></filter>
        <rect width="100%" height="100%" filter="url(#grain)" />
      </svg>
    </>
  );
}
