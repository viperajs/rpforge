// Pure helpers: everything on screen is a function of the (fractional) frame.

export const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
/** 0 before `a`, 1 after `b`, linear between. */
export const seg = (f: number, a: number, b: number) => clamp((f - a) / (b - a));

export const ease = {
  l: (t: number) => t,
  i: (t: number) => t * t * t,
  o: (t: number) => 1 - (1 - t) ** 3,
  o5: (t: number) => 1 - (1 - t) ** 5,
  io: (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2),
  /** Past the target and back: overshoot. */
  b: (t: number) => {
    const s = 1.9;
    return 1 + (s + 1) * (t - 1) ** 3 + s * (t - 1) ** 2;
  },
  /** A spring that has settled by t = 1. */
  s: (t: number) => 1 - Math.exp(-6.2 * t) * Math.cos(9.4 * t),
  /** Stays, then jumps at the end. */
  h: (t: number) => (t >= 1 ? 1 : 0),
} as const;
export type Ease = keyof typeof ease;

/** An underdamped spring from 0 to 1. `t` is frames since release, `period`
 * the frames of one swing, `damp` 0..1 (lower rings longer). */
export function spring(t: number, period = 16, damp = 0.5): number {
  if (t <= 0) return 0;
  const w0 = (2 * Math.PI) / period;
  const wd = w0 * Math.sqrt(1 - damp * damp);
  return 1 - Math.exp(-damp * w0 * t) * (Math.cos(wd * t) + ((damp * w0) / wd) * Math.sin(wd * t));
}

/** 0 → 1 → 0 over `dur` frames, starting at 0. */
export const bump = (t: number, dur: number) => (t <= 0 || t >= dur ? 0 : Math.sin((Math.PI * t) / dur));
/** A hit: instant 1, then decays. */
export const decay = (t: number, half = 3) => (t < 0 ? 0 : Math.exp((-t * Math.LN2) / half));

/** Deterministic 0..1 from an integer (and an optional stream). */
export function rand(n: number, stream = 0): number {
  let h = (Math.imul(n | 0, 374761393) + Math.imul(stream | 0, 668265263)) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  h ^= h >>> 16;
  return (h >>> 0) / 4294967296;
}

/** Smooth 1-D value noise, -1..1. */
export function noise(x: number, stream = 0): number {
  const i = Math.floor(x);
  const t = x - i;
  const u = t * t * (3 - 2 * t);
  return lerp(rand(i, stream), rand(i + 1, stream), u) * 2 - 1;
}

export type Vec = readonly [number, number];
export const vlerp = (a: Vec, b: Vec, t: number): Vec => [lerp(a[0], b[0], t), lerp(a[1], b[1], t)];

/** Keyframes: [frame, value, ease into this key]. Holds before the first and
 * after the last. */
export type Key<T> = readonly [number, T, Ease?];
function span<T>(keys: readonly Key<T>[], f: number): [T, T, number] {
  if (f <= keys[0][0]) return [keys[0][1], keys[0][1], 0];
  for (let i = 1; i < keys.length; i++) {
    if (f < keys[i][0]) {
      const t = (f - keys[i - 1][0]) / (keys[i][0] - keys[i - 1][0]);
      return [keys[i - 1][1], keys[i][1], ease[keys[i][2] ?? 'io'](t)];
    }
  }
  const last = keys[keys.length - 1][1];
  return [last, last, 0];
}
export function key(keys: readonly Key<number>[], f: number): number {
  const [a, b, t] = span(keys, f);
  return lerp(a, b, t);
}
export function keyV(keys: readonly Key<Vec>[], f: number): Vec {
  const [a, b, t] = span(keys, f);
  return vlerp(a, b, t);
}
export function keySpan<T>(keys: readonly Key<T>[], f: number): [T, T, number] {
  return span(keys, f);
}
