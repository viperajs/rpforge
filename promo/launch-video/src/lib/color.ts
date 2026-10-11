import {lerp} from './motion';

type RGB = [number, number, number];

/** Parses "#rrggbb" or "rgb(r, g, b)". */
const parse = (c: string): RGB => {
  if (c.startsWith('#')) return [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)) as RGB;
  const m = c.match(/rgba?\(([^)]+)\)/);
  if (!m) throw new Error(`Unsupported colour: ${c}`);
  return m[1].split(',').slice(0, 3).map((v) => parseFloat(v)) as RGB;
};

/** Linear blend of two opaque colours, `t` = 0 → a, 1 → b. */
export const mixColor = (a: string, b: string, t: number) => {
  const pa = parse(a);
  const pb = parse(b);
  return `rgb(${pa.map((v, i) => Math.round(lerp(v, pb[i], t))).join(',')})`;
};
