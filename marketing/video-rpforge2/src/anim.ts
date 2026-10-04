import {Easing, interpolate} from 'remotion';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
const ease = Easing.bezier(0.25, 0.1, 0.25, 1);

/** 0 → 1 between two frames, eased. */
export const ramp = (frame: number, from: number, to: number) =>
  interpolate(frame, [from, to], [0, 1], {...clamp, easing: ease});

/** Opacity for a scene: fade in at the start, out at the end. */
export const sceneOpacity = (frame: number, duration: number, fadeIn = 10, fadeOut = 10) =>
  Math.min(ramp(frame, 0, fadeIn), 1 - ramp(frame, duration - fadeOut, duration));

/** A calm entrance: fade plus a short upward drift. */
export const rise = (frame: number, start: number, length = 16, distance = 24) => {
  const p = ramp(frame, start, start + length);
  return {opacity: p, transform: `translateY(${(1 - p) * distance}px)`};
};
