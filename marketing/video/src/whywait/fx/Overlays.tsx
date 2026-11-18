/**
 * What sits over (or between) every shot: film grain, scanlines and a
 * vignette; a small HUD frame whose status follows the story; flashes, the
 * brand's diagonal slash wipe, embers and speed lines.
 */
import { AbsoluteFill, random } from 'remotion';
import { clamp, ease, lerp, prog } from '../../kit/motion';
import { F, K, useBox } from '../theme';

/** Film grain: a new noise field every frame, drawn at half size and scaled up. */
export const Grain: React.FC<{ frame: number; opacity?: number }> = ({ frame, opacity = 0.09 }) => {
  const { W, H } = useBox();
  return (
    <svg width={W / 2} height={H / 2} style={{ position: 'absolute', left: 0, top: 0, transform: 'scale(2)', transformOrigin: '0 0', mixBlendMode: 'overlay', opacity, pointerEvents: 'none' }}>
      <filter id="ww-grain" x="0" y="0" width="100%" height="100%">
        <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves={2} seed={frame % 12} />
        <feColorMatrix type="matrix" values="0 0 0 0 0.5  0 0 0 0 0.5  0 0 0 0 0.5  0.9 0.9 0.9 0 -0.75" />
      </filter>
      <rect width="100%" height="100%" filter="url(#ww-grain)" />
    </svg>
  );
};

export const Scanlines: React.FC<{ opacity?: number }> = ({ opacity = 0.5 }) => (
  <AbsoluteFill style={{ backgroundImage: 'repeating-linear-gradient(to bottom, rgba(255,255,255,0.035) 0px, rgba(255,255,255,0.035) 1px, transparent 1px, transparent 4px)', opacity, pointerEvents: 'none' }} />
);

export const Vignette: React.FC<{ strength?: number }> = ({ strength = 0.62 }) => (
  <AbsoluteFill style={{ background: `radial-gradient(ellipse at 50% 46%, transparent 48%, rgba(0,0,0,${strength}) 100%)`, pointerEvents: 'none' }} />
);

/**
 * Corner brackets and a status line. The top pair and the labels sit at the
 * edge of the safe area; the bottom pair mirrors them, so the frame is
 * centred in the picture (in 9:16 that puts them under the apps' own
 * caption bar, which is fine for two brackets).
 */
export const HudFrame: React.FC<{ t: number; status: string; tone: string; show?: number }> = ({ t, status, tone, show = 1 }) => {
  const { safe, portrait, H } = useBox();
  if (show <= 0.01) return null;
  const pad = portrait ? 6 : 0, len = 34, w = 3;
  const x0 = safe.x - pad, y0 = safe.y - pad, x1 = safe.x + safe.w + pad, y1 = H - y0;
  const corner = (x: number, y: number, dx: number, dy: number) => (
    <g key={`${x}-${y}`}>
      <rect x={dx > 0 ? x : x - len} y={dy > 0 ? y : y - w} width={len} height={w} fill="#ffffff" />
      <rect x={dx > 0 ? x : x - w} y={dy > 0 ? y : y - len} width={w} height={len} fill="#ffffff" />
    </g>
  );
  const blink = Math.floor(t * 2) % 2 === 0 ? 1 : 0.35;
  const label = { fontFamily: F.mono, fontWeight: 700, fontSize: portrait ? 21 : 19, letterSpacing: '0.16em' } as const;
  return (
    <AbsoluteFill style={{ opacity: 0.55 * show, pointerEvents: 'none' }}>
      <svg width="100%" height="100%" style={{ position: 'absolute', inset: 0 }}>
        {corner(x0, y0, 1, 1)}{corner(x1, y0, -1, 1)}{corner(x0, y1, 1, -1)}{corner(x1, y1, -1, -1)}
      </svg>
      <div style={{ position: 'absolute', left: x0 + 18, top: y0 + 14, display: 'flex', alignItems: 'center', gap: 10, color: '#ffffff', ...label }}>
        <span style={{ width: 11, height: 11, borderRadius: 6, background: tone, opacity: blink, boxShadow: `0 0 12px ${tone}` }} />
        <span>PC // <span style={{ color: tone }}>{status}</span></span>
      </div>
      <div style={{ position: 'absolute', right: (portrait ? 1080 : 1920) - x1 + 18, top: y0 + 14, color: '#ffffff', ...label, fontVariantNumeric: 'tabular-nums' }}>
        {`00:${String(Math.floor(t)).padStart(2, '0')}:${String(Math.floor((t % 1) * 30)).padStart(2, '0')}`}
      </div>
    </AbsoluteFill>
  );
};

/** A full-frame flash that decays from `at`. */
export const Flash: React.FC<{ t: number; at: number; color?: string; dur?: number; peak?: number }> = ({ t, at, color = '#ffffff', dur = 0.22, peak = 0.9 }) => {
  if (t < at || t > at + dur) return null;
  const p = (t - at) / dur;
  return <AbsoluteFill style={{ background: color, opacity: peak * (1 - p) * (1 - p), mixBlendMode: 'screen', pointerEvents: 'none' }} />;
};

/**
 * The slash wipe: a wide diagonal slab of heat crosses the frame, thin stripes
 * ahead of and behind it. At `at` it covers the whole frame, which is when the
 * shot underneath changes.
 */
export const SLASH = 0.2; // seconds either side of the cut
export const Slash: React.FC<{ t: number; at: number; dir?: 1 | -1; dark?: boolean }> = ({ t, at, dir = 1, dark = false }) => {
  const { W, H } = useBox();
  if (t < at - SLASH || t > at + SLASH) return null;
  const p = prog(t, at - SLASH, at + SLASH);
  const tan = 0.34, lean = H * tan, slab = W + lean + 80;       // wide enough to cover the frame, lean and all
  const x = lerp(-slab - lean - 200, W + 200, p);                 // the slab's bottom-left corner; at p = 0.5 every row is covered
  const bar = (offset: number, width: number, fill: string, key: string) => (
    <div key={key} style={{ position: 'absolute', top: -40, height: H + 80, left: x + offset, width, background: fill, transform: `skewX(${-Math.atan(tan) * 57.2958}deg)`, transformOrigin: '0 100%' }} />
  );
  return (
    <AbsoluteFill style={{ transform: dir === 1 ? undefined : 'scaleX(-1)', pointerEvents: 'none' }}>
      {bar(slab + 150, 26, K.amber, 'a')}
      {bar(slab + 70, 46, K.orange, 'b')}
      {bar(0, slab + 40, dark ? `linear-gradient(90deg, ${K.bg}, #15090a)` : `linear-gradient(90deg, ${K.red}, ${K.orange})`, 'c')}
      {bar(-90, 50, dark ? K.orange : K.red, 'd')}
      {bar(-170, 22, '#ffffff', 'e')}
    </AbsoluteFill>
  );
};

/** Embers rising: seeded sparks that drift up, flicker and die. `amount` 0..1 scales how many burn. */
export const Embers: React.FC<{ t: number; n?: number; amount?: number; seed?: string; speed?: number }> = ({ t, n = 46, amount = 1, seed = 'ember', speed = 1 }) => {
  const { W, H } = useBox();
  const out = [];
  for (let i = 0; i < Math.round(n * clamp(amount)); i++) {
    const r = (k: string) => random(`${seed}-${i}-${k}`);
    const life = 2.2 + 2.6 * r('l'), p = (((t * speed + r('o') * life) % life) + life) % life / life;
    const x = r('x') * W + 60 * Math.sin(t * (0.6 + r('w')) + i) * p;
    const y = H * (1.05 - p * (0.7 + 0.5 * r('h')));
    const size = (2 + 5 * r('s')) * (1 - p * 0.6);
    const a = Math.min(1, p * 8) * (1 - p) * (0.6 + 0.4 * Math.sin(t * 22 + i));
    out.push(<circle key={i} cx={x} cy={y} r={size} fill={r('c') > 0.5 ? K.amber : K.orange} opacity={a} />);
    out.push(<circle key={`g${i}`} cx={x} cy={y} r={size * 3.4} fill={K.orange} opacity={a * 0.16} />);
  }
  return <svg width={W} height={H} style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }}>{out}</svg>;
};

/** Lines thrown out from a point on an impact at `at`. */
export const SpeedLines: React.FC<{ t: number; at: number; cx: number; cy: number; color?: string; n?: number; dur?: number }> = ({ t, at, cx, cy, color = '#ffffff', n = 44, dur = 0.5 }) => {
  const { W, H } = useBox();
  if (t < at || t > at + dur) return null;
  const p = (t - at) / dur, reach = Math.hypot(W, H) * 0.62, out = [];
  for (let i = 0; i < n; i++) {
    const a = (i / n) * Math.PI * 2 + random(`sl-a${i}`) * 0.2, l = 0.25 + 0.75 * random(`sl-l${i}`);
    const r0 = reach * lerp(0.14, 0.75, ease(p)) * (0.7 + 0.3 * l), r1 = r0 + reach * 0.38 * l * (1 - p * 0.5);
    const w = 0.012 + 0.02 * random(`sl-w${i}`);
    const pt = (r: number, da: number) => `${cx + r * Math.cos(a + da)},${cy + r * Math.sin(a + da)}`;
    out.push(<polygon key={i} points={`${pt(r0, 0)} ${pt(r1, -w)} ${pt(r1, w)}`} fill={color} opacity={(1 - p) * (0.35 + 0.5 * l)} />);
  }
  return <svg width={W} height={H} style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }}>{out}</svg>;
};
