/**
 * Sky pieces: soft clouds that pass the camera (a seeded field that repeats
 * every `tile` units, so the camera can fall or climb for as long as it likes)
 * and smoke puffs. Flat shapes with soft gradients, no outlines.
 */
import { random } from 'remotion';
import { clamp } from '../../kit/motion';

export const SkyDefs: React.FC<{ id: string; tint?: string }> = ({ id, tint = '#c9dcef' }) => (
  <defs>
    <linearGradient id={`${id}-cloud`} x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stopColor="#ffffff" /><stop offset="1" stopColor={tint} />
    </linearGradient>
    <radialGradient id={`${id}-smoke`} cx="0.45" cy="0.4" r="0.6">
      <stop offset="0" stopColor="#3b3f48" stopOpacity={0.9} /><stop offset="1" stopColor="#3b3f48" stopOpacity={0} />
    </radialGradient>
  </defs>
);

/** One cloud: a few overlapping rounded puffs on a flat base. */
export const Cloud: React.FC<{ id: string; x: number; y: number; s: number; seed: string; opacity?: number }> = ({ id, x, y, s, seed, opacity = 1 }) => {
  const r = (k: string) => random(`${seed}-${k}`);
  const puffs = [[-1.1, 0.1, 0.55], [-0.45, -0.25, 0.75], [0.25, -0.4, 0.9], [0.95, -0.05, 0.62], [1.45, 0.2, 0.42]];
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`} opacity={opacity}>
      {puffs.map(([px, py, pr], k) => <circle key={k} cx={100 * px + 20 * (r(`x${k}`) - 0.5)} cy={100 * py} r={100 * pr * (0.85 + 0.3 * r(`r${k}`))} fill={`url(#${id}-cloud)`} />)}
      <rect x={-170} y={0} width={340} height={70} rx={35} fill={`url(#${id}-cloud)`} />
    </g>
  );
};

/** Clouds passing the camera: `travel` moves the field (positive = the clouds rise, the camera falls). */
export const CloudField: React.FC<{ id: string; seed: string; n: number; travel: number; xr: number; tile?: number; s0?: number; s1?: number; opacity?: number }> =
  ({ id, seed, n, travel, xr, tile = 2600, s0 = 0.5, s1 = 1.2, opacity = 0.9 }) => {
    const out = [];
    for (let i = 0; i < n; i++) {
      const r = (k: string) => random(`${seed}-${i}-${k}`);
      const z = 0.6 + 0.8 * r('z');
      const raw = r('y') * tile - travel * z;
      const y = (((raw % tile) + tile) % tile) - tile / 2;
      out.push(<Cloud key={i} id={id} seed={`${seed}-${i}`} x={(r('x') * 2 - 1) * xr} y={y} s={(s0 + (s1 - s0) * r('s')) * z} opacity={opacity * clamp(z - 0.2)} />);
    }
    return <g>{out}</g>;
  };

/** Smoke from a moving source: puff i leaves `source(te)` at te = from + i * every (until `until`) and drifts, grows and fades. */
export const SmokeTrail: React.FC<{ id: string; t: number; from: number; until?: number; every: number; life: number; source: (te: number) => [number, number];
  drift?: [number, number]; r0?: number; r1?: number; opacity?: number; seed?: string }> =
  ({ id, t, from, until = Infinity, every, life, source, drift = [-60, -40], r0 = 18, r1 = 90, opacity = 0.8, seed = 'smoke' }) => {
    const out = [];
    const first = Math.max(0, Math.ceil((t - life - from) / every));
    for (let i = first; from + i * every <= Math.min(t, until); i++) {
      const te = from + i * every, age = (t - te) / life;
      if (age < 0 || age > 1) continue;
      const [x, y] = source(te), j = random(`${seed}-${i}`), k = random(`${seed}-k${i}`);
      out.push(<circle key={i} cx={x + drift[0] * (t - te) + 18 * (j - 0.5)} cy={y + drift[1] * (t - te) + 18 * (k - 0.5)}
        r={r0 + (r1 - r0) * Math.sqrt(age) * (0.8 + 0.4 * j)} fill={`url(#${id}-smoke)`} opacity={opacity * (1 - age) * (1 - age)} />);
    }
    return <g>{out}</g>;
  };
