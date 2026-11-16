/**
 * Scene 5b — open water ("and the sailor rockets to the surface..."). The
 * camera rises with the sailor: bubbles and specks stream past, faster on
 * "rockets", and the water lightens toward the surface. On "surface" the
 * bright surface comes into view, the camera stops and he shoots out of the
 * top of the frame. Then the dark rises after him (the wipe to the brand,
 * drawn by Short with `wipeMask`).
 */
import { random } from 'remotion';
import { useLayout } from '../../kit/layout';
import { clamp, ease, easeIn, easeOut, lerp, prog } from '../../kit/motion';
import { Gradient, Stage } from '../../kit/Stage';
import { Sailor } from '../art/Sailor';
import { CUE, CUT } from '../timing';
import { Rays } from './Hook';

/** The wipe: from just before "straight" until the brand's background is all that is left. */
export const WIPE = { from: CUT.brand - 0.08, to: CUT.brand + 0.42 };

function mix(a: string, b: string, p: number) {
  const ca = [1, 3, 5].map(i => parseInt(a.slice(i, i + 2), 16)), cb = [1, 3, 5].map(i => parseInt(b.slice(i, i + 2), 16));
  return '#' + ca.map((v, i) => Math.round(lerp(v, cb[i], p)).toString(16).padStart(2, '0')).join('');
}

/** How fast the camera rises (stage units a second): steady, quicker on "rockets", still once the surface is in view. */
const speed = (s: number) => lerp(650, 2000, ease(prog(s, CUE.rockets - 0.15, CUE.rockets + 0.35))) * (1 - ease(prog(s, CUE.surface - 0.15, CUE.surface + 0.3)));
function travelled(t: number) {
  let d = 0;
  for (let s = CUT.water; s < t; s += 1 / 240) d += speed(s) / 240;
  return d;
}

/** Bubbles and specks the camera passes: a seeded field that repeats every `tile` units. */
const Passing: React.FC<{ t: number; d: number; v: number; n: number; seed: string; xr: number; r0: number; r1: number; specks?: boolean }> =
  ({ t, d, v, n, seed, xr, r0, r1, specks = false }) => {
    const tile = 2800, out = [];
    for (let i = 0; i < n; i++) {
      const r = (k: string) => random(`${seed}-${i}-${k}`);
      const z = 0.5 + r('z');                                  // nearer ones are bigger and pass faster
      const raw = r('y') * tile + d * z - t * (specks ? 10 : 90) * z;
      const y = (((raw % tile) + tile) % tile) - tile / 2;
      const x = (r('x') * 2 - 1) * xr + 16 * Math.sin(t * 2 + i);
      const rad = (r0 + (r1 - r0) * r('r')) * z, stretch = 1 + (v / 1300) * z;
      const a = (specks ? 0.35 : 0.5) * clamp(z - 0.3);
      if (specks) out.push(<ellipse key={i} cx={x} cy={y} rx={rad} ry={rad * stretch * 1.6} fill="#d6f1ff" opacity={a} />);
      else {
        out.push(<ellipse key={i} cx={x} cy={y} rx={rad} ry={rad * stretch} fill="url(#as-bub)" opacity={a} />);
        out.push(<circle key={`g${i}`} cx={x - rad * 0.35} cy={y - rad * 0.35 * stretch} r={Math.max(1, rad * 0.22)} fill="#ffffff" opacity={a * 0.8} />);
      }
    }
    return <g>{out}</g>;
  };

export const Ascent: React.FC<{ t: number }> = ({ t }) => {
  const L = useLayout();
  const top = L.portrait ? -780 : -615, xr = L.portrait ? 600 : 1340;
  const depth = ease(prog(t, CUT.water, CUE.surface + 0.4));
  const d = travelled(t), v = speed(t);
  // the sailor: comes up into the frame, rides with the camera, then leaves through the top
  const feet = lerp(700, 330, easeOut(prog(t, CUT.water, CUT.water + 0.7))) - 1500 * easeIn(prog(t, CUE.surface - 0.08, WIPE.from + 0.02));
  const surfaceY = lerp(top - 420, top + 160, easeOut(prog(t, CUE.surface - 0.3, CUE.surface + 0.45)));
  const wave: string[] = [];
  for (let x = -1500; x <= 1500; x += 30) wave.push(`${x},${surfaceY + 16 * Math.sin(x / 74 + t * 3) + 8 * Math.sin(x / 33 - t * 5)}`);
  return (
    <Stage zoom={1 + 0.03 * prog(t, CUT.water, CUT.brand)} bg={<Gradient id="as-bg" stops={[
      [0, mix('#0b3556', '#6cc8f0', depth)], [0.5, mix('#06203a', '#2b8fc8', depth)], [1, mix('#010a14', '#0f4f7d', depth)]]} />}>
      <defs>
        <radialGradient id="as-bub" cx="0.38" cy="0.35" r="0.65">
          <stop offset="0" stopColor="#ffffff" stopOpacity={0.8} /><stop offset="0.45" stopColor="#c8ecff" stopOpacity={0.3} /><stop offset="1" stopColor="#7cc4f0" stopOpacity={0.12} />
        </radialGradient>
        <linearGradient id="as-surf" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffffff" /><stop offset="1" stopColor="#a7e2fa" />
        </linearGradient>
        <linearGradient id="as-glow" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#eafaff" stopOpacity={0.6} /><stop offset="1" stopColor="#eafaff" stopOpacity={0} />
        </linearGradient>
      </defs>
      <Rays t={t} strength={0.18 + 0.3 * depth} id="as" />
      <Passing t={t} d={d} v={v} n={70} seed="as-speck" xr={xr} r0={1.2} r1={2.6} specks />
      <Passing t={t} d={d * 0.8} v={v * 0.8} n={26} seed="as-far" xr={xr} r0={4} r1={9} />
      {/* the air he breathes out trails behind him */}
      {Array.from({ length: 18 }, (_, i) => {
        const k = (((i * 47 + d * 0.55) % 760) + 760) % 760, r = (q: string) => random(`as-trail-${i}-${q}`);
        const sway = 12 * Math.sin(t * 1.7);
        return <circle key={i} cx={sway + (r('x') - 0.5) * (30 + k * 0.35)} cy={feet - 420 + k} r={(3 + 7 * r('r')) * (1 + k / 900)} fill="url(#as-bub)" opacity={0.75 * (1 - k / 760)} />;
      })}
      <g transform={`translate(${12 * Math.sin(t * 1.7)} ${feet}) rotate(${3 * Math.sin(t * 1.3)}) scale(0.9)`}>
        <Sailor id="as-sailor" inflate={1} armL={22 + 5 * Math.sin(t * 3)} armR={22 + 5 * Math.sin(t * 3 + 1.4)} lookY={-0.7} wet={1} />
      </g>
      <Passing t={t} d={d * 1.25} v={v * 1.25} n={22} seed="as-near" xr={xr} r0={8} r1={18} />
      {/* the surface from below, and its light */}
      <rect x={-1500} y={surfaceY} width={3000} height={420} fill="url(#as-glow)" />
      <path d={`M -1500 ${top - 900} L ${wave.join(' L ')} L 1500 ${top - 900} Z`} fill="url(#as-surf)" opacity={0.92} />
      {Array.from({ length: 9 }, (_, k) => (
        <ellipse key={k} cx={-700 + 175 * k + 40 * Math.sin(t * 2 + k)} cy={surfaceY - 30} rx={60} ry={9} fill="#ffffff" opacity={0.5} />
      ))}
    </Stage>
  );
};

/** The dark rising after him: a soft edge from the bottom of the frame to above its top, as a CSS mask
 *  over the ascent (the end card's own background shows where the ascent fades out). */
export function wipeMask(t: number, H: number) {
  const e = lerp(H + 240, -60, ease(prog(t, WIPE.from, WIPE.to)));
  return `linear-gradient(to bottom, black 0px, black ${(e - 220).toFixed(1)}px, transparent ${e.toFixed(1)}px)`;
}
