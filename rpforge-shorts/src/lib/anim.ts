import {interpolate, spring, type SpringConfig} from 'remotion';
import {VIDEO} from '../theme';

export const sec = (s: number) => Math.round(s * VIDEO.fps);

/** 0 → 1 spring that starts `delay` frames in. */
export const springAt = (frame: number, delay: number, config: Partial<SpringConfig>) =>
  spring({frame: frame - delay, fps: VIDEO.fps, config});

/** Linear 0 → 1 between two frames, clamped. */
export const progress = (frame: number, from: number, to: number) =>
  interpolate(frame, [from, to], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});

/** Maps 0..1 onto a range without clamping, so springs keep their overshoot. */
export const mix = (t: number, from: number, to: number) => from + (to - from) * t;

/** Smooth 0 → 1 over the last `length` frames of a scene, for its exit. */
export const exitProgress = (frame: number, duration: number, length = 8) => {
  const t = progress(frame, duration - length, duration);
  return t * t * (3 - 2 * t);
};
