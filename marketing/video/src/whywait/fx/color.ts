import { clamp, lerp } from '../../kit/motion';

/** Mixes two #rrggbb colours. */
export function mix(a: string, b: string, p: number) {
  const q = clamp(p);
  const ca = [1, 3, 5].map(i => parseInt(a.slice(i, i + 2), 16)), cb = [1, 3, 5].map(i => parseInt(b.slice(i, i + 2), 16));
  return '#' + ca.map((v, i) => Math.round(lerp(v, cb[i], q)).toString(16).padStart(2, '0')).join('');
}
