/**
 * Small tools for synthesising sound effects: seeded noise (so every run
 * writes the same files), one-pole filters, and a normalising WAV writer.
 */
import { writeWav } from './cut.mjs';

export const SR = 44100;
export function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
export const buf = s => new Float64Array(Math.round(s * SR));
export const lowpass = (x, hz) => { const k = 1 - Math.exp(-2 * Math.PI * hz / SR); let y = 0; return x.map(v => (y += k * (v - y))); };
export const highpass = (x, hz) => { const lp = lowpass(x, hz); return x.map((v, i) => v - lp[i]); };
export const band = (x, lo, hi) => lowpass(highpass(x, lo), hi);
/** Writes `x` normalised to `peak`. */
export function save(file, x, peak = 0.9) {
  let m = 0; for (const v of x) m = Math.max(m, Math.abs(v));
  const g = m ? peak / m : 1;
  writeWav(file, Float32Array.from(x, v => v * g));
}
