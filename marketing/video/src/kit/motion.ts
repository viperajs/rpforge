/** Small, pure motion helpers: every value is a function of time only. */
import { Easing, random } from 'remotion';

export const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const prog = (t: number, a: number, b: number) => clamp((t - a) / (b - a));
export const lerp = (a: number, b: number, p: number) => a + (b - a) * p;
export const ease = Easing.bezier(0.45, 0, 0.2, 1);      // smooth in-out
export const easeOut = Easing.bezier(0.16, 1, 0.3, 1);    // fast start, long settle
export const easeIn = Easing.bezier(0.55, 0, 0.9, 0.3);
/** 1 at t0, then decays (0 before t0). */
export const bump = (t: number, t0: number, rate = 8) => (t < t0 ? 0 : Math.exp(-(t - t0) * rate));
/** 0 → 1 → 0 over [a, b]. */
export const arc = (t: number, a: number, b: number) => Math.sin(Math.PI * prog(t, a, b));
/** An overshooting settle: 0 → ~1.08 → 1 over d seconds from t0. */
export function spring(t: number, t0: number, d = 0.5) {
  const p = prog(t, t0, t0 + d);
  return p >= 1 ? 1 : 1 - Math.exp(-6 * p) * Math.cos(9 * p);
}
/** Smooth value noise in -1..1 for drift and flicker. */
export function noise(t: number, seed: number) {
  const i = Math.floor(t), f = t - i, u = f * f * (3 - 2 * f);
  return lerp(random(`n${seed}-${i}`), random(`n${seed}-${i + 1}`), u) * 2 - 1;
}
