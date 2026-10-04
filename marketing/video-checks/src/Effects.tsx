import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {C} from './theme';
import {DROPS, EV, fr, KICKS} from './time';

// Global attention layer: beat bump, glitch cuts, drop shockwaves + sparks,
// embers, a light sweep and film grain. All deterministic: "random" values
// come from a hash of the particle index, never Math.random().
const hash = (i: number, s: number) => {
  const x = Math.sin(i * 12.9898 + s * 78.233) * 43758.5453;
  return x - Math.floor(x);
};

const GLITCH_CUTS = EV.glitchCuts.map(fr);
const FIXED_DROP = fr(EV.fixed);

/** Camera punch on every kick. */
export const beatBump = (f: number) => {
  let last = -1;
  for (const k of KICKS) if (k <= f) last = k;
  return last < 0 ? 1 : 1 + 0.018 * Math.exp(-(f - last) / 3);
};

/** Glitch strength around a whip cut: 2 frames before to 3 after. */
export const glitchAt = (f: number) => {
  for (const c of GLITCH_CUTS) {
    const d = f - c;
    if (d >= -2 && d <= 3) return {k: 1 - Math.abs(d + 0.5) / 4, c};
  }
  return null;
};

/** Transform for the scene layer during a glitch cut: jitter + skew. */
export const glitchTransform = (f: number) => {
  const g = glitchAt(f);
  if (!g) return '';
  const j = (hash(f, 3) - 0.5) * 40 * g.k;
  return `translateX(${j.toFixed(1)}px) skewX(${((hash(f, 4) - 0.5) * 10 * g.k).toFixed(2)}deg)`;
};

export const GlitchBands: React.FC = () => {
  const f = useCurrentFrame();
  const {width, height} = useVideoConfig();
  const g = glitchAt(f);
  if (!g) return null;
  return (
    <AbsoluteFill style={{mixBlendMode: 'screen'}}>
      {Array.from({length: 7}, (_, k) => {
        const y = hash(f * 9 + k, 1) * height;
        const h = 2 + hash(f * 9 + k, 2) * 18;
        const x = (hash(f * 9 + k, 5) - 0.5) * width * 0.3;
        const col = k % 3 === 0 ? 'rgba(0,220,255,0.3)' : k % 3 === 1 ? 'rgba(249,115,22,0.35)' : 'rgba(255,40,90,0.28)';
        return <div key={k} style={{position: 'absolute', left: x, top: y, width, height: h, background: col, opacity: g.k}} />;
      })}
      <AbsoluteFill style={{background: 'repeating-linear-gradient(0deg, rgba(255,255,255,0.06) 0 2px, transparent 2px 6px)', opacity: g.k}} />
    </AbsoluteFill>
  );
};

/** Expanding rings on each drop; green on the "fixed" drop. */
export const Shockwaves: React.FC = () => {
  const f = useCurrentFrame();
  const {width, height} = useVideoConfig();
  const out: React.ReactNode[] = [];
  for (const d of DROPS) {
    const color = d === FIXED_DROP ? '16,185,129' : '249,115,22';
    for (const [n, delay] of [[0, 0], [1, 4]]) {
      const t = f - d - delay;
      if (t < 0 || t > 22) continue;
      const p = t / 22;
      const e = 1 - Math.pow(1 - p, 3);
      const R = 30 + Math.max(width, height) * 0.62 * e;
      out.push(
        <div key={`${d}-${n}`} style={{position: 'absolute', left: width / 2 - R, top: height * 0.46 - R, width: R * 2, height: R * 2,
          borderRadius: '50%', border: `${(1 - p) * 12 + 2}px solid rgba(${color},${0.85 * Math.pow(1 - p, 1.4)})`,
          boxShadow: `0 0 ${40 * (1 - p)}px rgba(${color},${0.6 * (1 - p)}), inset 0 0 ${30 * (1 - p)}px rgba(${color},${0.4 * (1 - p)})`}} />,
      );
    }
  }
  return <AbsoluteFill style={{pointerEvents: 'none'}}>{out}</AbsoluteFill>;
};

/** Spark burst from the centre on each drop. */
export const Sparks: React.FC = () => {
  const f = useCurrentFrame();
  const {width, height} = useVideoConfig();
  const out: React.ReactNode[] = [];
  for (const d of DROPS) {
    const t = f - d;
    if (t < 0 || t > 34) continue;
    const green = d === FIXED_DROP;
    for (let i = 0; i < 54; i++) {
      const a = hash(i + d, 1) * Math.PI * 2;
      const v = 14 + hash(i + d, 2) * 34;
      const dist = (v * (1 - Math.pow(0.9, t))) / 0.1;
      const x = width / 2 + Math.cos(a) * dist;
      const y = height * 0.46 + Math.sin(a) * dist + 0.4 * t * t;
      const life = 1 - t / (20 + hash(i, 3) * 14);
      if (life <= 0) continue;
      const len = 6 + hash(i, 4) * 22 * Math.pow(0.9, t);
      const hue = green ? (i % 3 ? '#6ee7b7' : '#d1fae5') : i % 3 === 0 ? '#fff7ed' : i % 3 === 1 ? '#fdba74' : C.accent;
      out.push(
        <div key={`${d}-${i}`} style={{position: 'absolute', left: x, top: y, width: len, height: 3 + hash(i, 5) * 3, borderRadius: 4,
          background: hue, opacity: life, transform: `rotate(${a}rad)`, transformOrigin: '0 50%', boxShadow: `0 0 10px ${hue}`}} />,
      );
    }
  }
  return <AbsoluteFill>{out}</AbsoluteFill>;
};

/** Slow embers drifting up; they brighten on the kick. */
export const Embers: React.FC = () => {
  const f = useCurrentFrame();
  const {width, height} = useVideoConfig();
  let last = -1;
  for (const k of KICKS) if (k <= f) last = k;
  const pulse = last < 0 ? 0 : Math.exp(-(f - last) / 6);
  return (
    <AbsoluteFill>
      {Array.from({length: 30}, (_, i) => {
        const speed = 0.8 + hash(i, 4) * 1.8;
        const span = height * 1.2;
        const y = height + 40 - ((f * speed + hash(i, 5) * span) % span);
        const x = hash(i, 3) * width + 22 * Math.sin(f / 38 + i);
        const s = 2 + hash(i, 6) * 4;
        const o = (0.18 + 0.3 * hash(i, 7)) * (0.7 + 0.3 * Math.sin(f / 7 + i)) + 0.35 * pulse;
        return <div key={i} style={{position: 'absolute', left: x, top: y, width: s, height: s, borderRadius: '50%',
          background: i % 4 ? C.accent : '#fdba74', opacity: Math.min(1, o), boxShadow: `0 0 ${8 + s * 2}px rgba(249,115,22,0.9)`}} />;
      })}
    </AbsoluteFill>
  );
};

/** A diagonal shine across the end card. */
export const Sweep: React.FC = () => {
  const f = useCurrentFrame();
  const start = fr(EV.endSweep);
  const t = (f - start) / 20;
  if (t < 0 || t > 1) return null;
  return (
    <AbsoluteFill style={{mixBlendMode: 'overlay',
      background: `linear-gradient(105deg, transparent ${t * 140 - 30}%, rgba(255,255,255,0.55) ${t * 140 - 18}%, transparent ${t * 140 - 6}%)`}} />
  );
};

/** Film grain: SVG turbulence with a new seed every frame. */
export const Grain: React.FC = () => {
  const f = useCurrentFrame();
  const {width, height} = useVideoConfig();
  return (
    <AbsoluteFill style={{opacity: 0.09, mixBlendMode: 'overlay', pointerEvents: 'none'}}>
      <svg width={width} height={height}>
        <filter id="grain">
          <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves={2} seed={f % 64} stitchTiles="stitch" />
          <feColorMatrix type="saturate" values="0" />
        </filter>
        <rect width={width} height={height} filter="url(#grain)" />
      </svg>
    </AbsoluteFill>
  );
};
