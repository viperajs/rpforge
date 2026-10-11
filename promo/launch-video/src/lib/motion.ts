import {Easing, spring} from 'remotion';
import {VIDEO} from '../brand';

export type Ease = (t: number) => number;

/**
 * One easing family for the whole piece, so every move feels like it comes
 * from the same hand.
 */
export const EASE = {
  // Entrances: fast start, long soft landing.
  out: Easing.bezier(0.16, 1, 0.3, 1),
  // Gentler entrance for secondary elements.
  outSoft: Easing.bezier(0.33, 1, 0.68, 1),
  // Exits: hesitate, then leave.
  in: Easing.bezier(0.55, 0, 0.9, 0.35),
  // Camera moves: zero velocity at both ends, so moves can be summed.
  move: Easing.bezier(0.65, 0, 0.35, 1),
  // The fast transitions: a hard push in the middle.
  whip: Easing.bezier(0.8, 0, 0.12, 1),
  // Arrive-heavy camera move: most of the travel early, long settle.
  glide: Easing.bezier(0.55, 0, 0.1, 1),
  // The dive: winds up, punches through, then a long soft brake.
  dive: Easing.bezier(0.7, 0, 0.18, 1),
  linear: (t: number) => t,
} satisfies Record<string, Ease>;

export const clamp = (x: number, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, x));
export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

/** 0 → 1 between two frames, clamped. */
export const progress = (frame: number, start: number, end: number) =>
  clamp((frame - start) / (end - start));

/** Eased 0 → 1 between two frames. */
export const ramp = (frame: number, start: number, end: number, ease: Ease = EASE.out) =>
  ease(progress(frame, start, end));

/** Eased value between two frames. */
export const tween = (
  frame: number,
  start: number,
  end: number,
  from: number,
  to: number,
  ease: Ease = EASE.out,
) => lerp(from, to, ramp(frame, start, end, ease));

/**
 * Springs. Damping ratios (ζ) are kept high: one small overshoot at most,
 * never a visible wobble.
 */
export const SPRING = {
  // ζ ≈ 1: settles with no overshoot.
  settle: {mass: 1, stiffness: 140, damping: 24},
  // ζ ≈ 0.75: one ~3% overshoot — for things that land.
  land: {mass: 0.9, stiffness: 220, damping: 21},
  // ζ ≈ 0.68: a stamp. ~5% overshoot, gone in 8 frames.
  stamp: {mass: 0.7, stiffness: 320, damping: 20.5},
} as const;

export const springAt = (frame: number, start: number, config: (typeof SPRING)[keyof typeof SPRING] = SPRING.settle) =>
  frame < start ? 0 : spring({frame: frame - start, fps: VIDEO.fps, config});

/** A decaying jolt (px) — for the frames right after something lands. */
export const jolt = (frame: number, at: number, amplitude: number, decay = 3.2, period = 7) => {
  const t = frame - at;
  if (t < 0) return 0;
  return amplitude * Math.exp(-t / decay) * Math.sin((2 * Math.PI * t) / period);
};

export {hash} from './hash';
