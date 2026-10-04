import {Easing, interpolate, spring} from 'remotion';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

/** 0 → 1 between two frames, eased (ease-out by default). */
export const ramp = (f: number, a: number, b: number, easing = Easing.out(Easing.cubic)) =>
  interpolate(f, [a, b], [0, 1], {...clamp, easing});

/** Lands hard on a beat: drops in from a larger size and un-blurs. */
export const slam = (f: number, at: number) => {
  const p = ramp(f, at, at + 7);
  return {
    opacity: ramp(f, at, at + 2, Easing.linear),
    transform: `scale(${1.22 - 0.22 * p})`,
    filter: p < 1 ? `blur(${(1 - p) * 8}px)` : undefined,
    // Red/cyan split that closes as the text lands.
    textShadow: p < 1 ? `${(1 - p) * 16}px 0 rgba(255,40,90,${0.85 * (1 - p)}), ${-(1 - p) * 16}px 0 rgba(0,220,255,${0.85 * (1 - p)})` : undefined,
  };
};

/** Whips in from the side with motion blur. */
export const whip = (f: number, at: number, from = 140) => {
  const p = ramp(f, at, at + 8, Easing.out(Easing.quad));
  return {
    opacity: ramp(f, at, at + 3, Easing.linear),
    transform: `translateX(${(1 - p) * from}px)`,
    filter: p < 1 ? `blur(${(1 - p) * 10}px)` : undefined,
  };
};

/** A calm entrance: fade plus a short upward drift. */
export const rise = (f: number, at: number, len = 10, dist = 26) => {
  const p = ramp(f, at, at + len);
  return {opacity: p, transform: `translateY(${(1 - p) * dist}px)`};
};

/** Springs up from 60% with a little overshoot. */
export const popIn = (f: number, at: number) => {
  const s = f < at ? 0 : spring({frame: f - at, fps: 30, config: {damping: 11, stiffness: 190, mass: 0.7}});
  return {opacity: ramp(f, at, at + 3, Easing.linear), transform: `scale(${0.6 + 0.4 * s})`};
};

/** Decaying camera shake, deterministic. */
export const shake = (f: number, at: number, amp = 12, len = 12) => {
  if (f < at || f > at + len) return 'translate(0px, 0px)';
  const k = 1 - (f - at) / len;
  const d = amp * k * k;
  return `translate(${(d * Math.sin(f * 2.7)).toFixed(2)}px, ${(d * 0.6 * Math.cos(f * 3.9)).toFixed(2)}px)`;
};
