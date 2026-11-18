/**
 * Kinetic type: one-line headline text fitted to a width, with the moves the
 * ad is cut from — a slam (scale, blur and a settle), a masked rise, colour
 * fringes that split and close, and slices that jump sideways for a few
 * frames. Every move is a pure function of time.
 */
import { fitText } from '@remotion/layout-utils';
import type { CSSProperties, ReactNode } from 'react';
import { random } from 'remotion';
import { bump, clamp, lerp, prog } from '../../kit/motion';
import { K } from '../theme';

export type Family = 'Barlow Condensed' | 'Outfit' | 'Inter' | 'JetBrains Mono';
export type Face = {
  size: number; family?: Family; weight?: number; italic?: boolean; tracking?: number;
  color?: string; fill?: string; glow?: string; lh?: number; upper?: boolean;
};
const familyOf = (f: Face): Family => f.family ?? 'Barlow Condensed';
/** Barlow headlines are italic unless told otherwise; the site's families are upright. */
const italicOf = (f: Face) => f.italic ?? familyOf(f) === 'Barlow Condensed';

export const expoOut = (p: number) => (p >= 1 ? 1 : 1 - Math.pow(2, -10 * clamp(p)));
export const backOut = (p: number, k = 1.9) => { const q = clamp(p) - 1; return 1 + (k + 1) * q * q * q + k * q * q; };

/** The font size that keeps `text` on one line within `width` (never above the face's own). */
export function fit(text: string, f: Face, width: number) {
  const { fontSize } = fitText({
    text: f.upper === false ? text : text.toUpperCase(), withinWidth: width, fontFamily: familyOf(f),
    fontWeight: String(f.weight ?? 900), letterSpacing: `${f.tracking ?? 0}em`,
    additionalStyles: { fontStyle: italicOf(f) ? 'italic' : 'normal' },
  });
  return Math.min(f.size, fontSize);
}

/** One line of headline text. Gradient fills are clipped to the glyphs; the padding keeps the italic's overhang inside the fill. */
export const Txt: React.FC<{ text: string; face: Face; width?: number; style?: CSSProperties }> = ({ text, face, width, style }) => {
  const size = width ? fit(text, face, width) : face.size;
  return (
    <span style={{
      display: 'inline-block', whiteSpace: 'nowrap', fontFamily: `'${familyOf(face)}', sans-serif`, fontWeight: face.weight ?? 900,
      fontStyle: italicOf(face) ? 'italic' : 'normal', fontSize: size, lineHeight: face.lh ?? 0.9,
      letterSpacing: `${face.tracking ?? 0}em`, textTransform: face.upper === false ? 'none' : 'uppercase',
      padding: '0.05em 0.18em', margin: '-0.05em -0.18em',
      ...(face.fill ? { backgroundImage: face.fill, WebkitBackgroundClip: 'text', backgroundClip: 'text', color: 'transparent' } : { color: face.color ?? K.ink }),
      filter: face.glow ? `drop-shadow(${face.glow})` : undefined, ...style,
    }}>{text}</span>
  );
};

/** The same line with cyan and magenta fringes `split` pixels to either side (0 = none). */
export const RgbTxt: React.FC<{ text: string; face: Face; width?: number; split: number; style?: CSSProperties }> = ({ text, face, width, split, style }) => {
  const f = { ...face, size: width ? fit(text, face, width) : face.size };
  const ghost = (color: string, dx: number) => (
    <span style={{ position: 'absolute', left: 0, top: 0, transform: `translate(${dx}px, ${dx * 0.1}px)`, mixBlendMode: 'screen', opacity: 0.9 }}>
      <Txt text={text} face={{ ...f, fill: undefined, glow: undefined, color }} />
    </span>
  );
  return (
    <span style={{ position: 'relative', display: 'inline-block', ...style }}>
      {split > 0.4 && ghost(K.cyan, -split)}
      {split > 0.4 && ghost(K.magenta, split)}
      <Txt text={text} face={f} />
    </span>
  );
};

/** Arrives big and blurred, lands in `dur` seconds and settles. Nothing before `at`. */
export const Slam: React.FC<{ t: number; at: number; from?: number; dur?: number; rot?: number; origin?: string; children: ReactNode; style?: CSSProperties }> =
  ({ t, at, from = 1.8, dur = 0.2, rot = 0, origin = '50% 50%', children, style }) => {
    if (t < at) return null;
    const p = prog(t, at, at + dur), e = expoOut(p);
    const settle = 1 - 0.03 * Math.sin(Math.PI * prog(t, at + dur, at + dur + 0.16));
    const blur = lerp(16, 0, e);
    return (
      <div style={{ transform: `scale(${lerp(from, 1, e) * settle}) rotate(${lerp(rot * 2.2, rot, e)}deg)`, transformOrigin: origin,
        opacity: clamp(p * 5), filter: blur > 0.4 ? `blur(${blur.toFixed(1)}px)` : undefined, ...style }}>{children}</div>
    );
  };

/** Slides up out of a mask. */
export const Rise: React.FC<{ t: number; at: number; dur?: number; children: ReactNode; style?: CSSProperties }> = ({ t, at, dur = 0.28, children, style }) => {
  if (t < at) return null;
  const e = expoOut(prog(t, at, at + dur));
  return (
    <div style={{ overflow: 'hidden', padding: '0.1em 0.5em', margin: '-0.1em -0.5em', ...style }}>
      <div style={{ transform: `translateY(${(1 - e) * 115}%)` }}>{children}</div>
    </div>
  );
};

/** Cuts its children into bands that jump sideways by up to `amount` pixels (0 = untouched). */
export const Slices: React.FC<{ amount: number; seed: string; bands?: number; children: ReactNode }> = ({ amount, seed, bands = 6, children }) => {
  if (amount < 0.5) return <>{children}</>;
  const cuts = [0];
  for (let k = 0; k < bands; k++) cuts.push(cuts[k] + 0.4 + random(`${seed}-h${k}`));
  const total = cuts[bands];
  return (
    <div style={{ position: 'relative' }}>
      <div style={{ visibility: 'hidden' }}>{children}</div>
      {Array.from({ length: bands }, (_, k) => {
        const top = (cuts[k] / total) * 100, bottom = 100 - (cuts[k + 1] / total) * 100;
        const dx = (random(`${seed}-x${k}`) - 0.5) * 2 * amount * (random(`${seed}-on${k}`) > 0.35 ? 1 : 0);
        return <div key={k} style={{ position: 'absolute', inset: 0, clipPath: `inset(${top}% -40% ${bottom}% -40%)`, transform: `translateX(${dx.toFixed(1)}px)` }}>{children}</div>;
      })}
    </div>
  );
};

/** 1 → 0 over `dur` from `at` (0 outside): how hard a glitch hits. */
export const burst = (t: number, at: number, dur = 0.2) => (t >= at && t < at + dur ? 1 - (t - at) / dur : 0);
/** A seed that changes every frame, so slices jump rather than drift. */
export const frameSeed = (t: number, name: string) => `${name}-${Math.round(t * 30)}`;
/** A decaying shake after an impact at `at`. */
export const shake = (t: number, at: number, amp = 14, rate = 10): [number, number] => {
  const b = bump(t, at, rate);
  return [amp * b * Math.sin(t * 97 + at), amp * b * Math.cos(t * 83 + at)];
};

/** Text that types itself between two times, with a caret. */
export const typed = (text: string, t: number, from: number, to: number) => text.slice(0, Math.round(text.length * clamp((t - from) / (to - from))));
