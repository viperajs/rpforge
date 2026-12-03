// Small motion helpers shared by every scene. Frames in, numbers out.
import { Easing, interpolate, spring } from 'remotion';

export const clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const;

/** 0→1 between two frames, eased. */
export function ramp(frame: number, from: number, to: number, easing = Easing.bezier(0.33, 0, 0.2, 1)): number {
  if (to <= from) return frame >= to ? 1 : 0;
  return interpolate(frame, [from, to], [0, 1], { ...clamp, easing });
}

/** A spring from a start frame: 0 → 1, overshooting a little (the house style). */
export function pop(frame: number, start: number, fps: number, opts: { damping?: number; stiffness?: number; mass?: number } = {}): number {
  return spring({ frame: frame - start, fps, config: { damping: opts.damping ?? 11, stiffness: opts.stiffness ?? 170, mass: opts.mass ?? 0.9 } });
}

/** A firm spring that settles without a wobble. */
export function settle(frame: number, start: number, fps: number): number {
  return spring({ frame: frame - start, fps, config: { damping: 18, stiffness: 140, mass: 1 } });
}

export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

/** Deterministic noise: the same frame always gives the same shake. */
export function rand(seed: number): number {
  const x = Math.sin(seed * 12.9898 + 78.233) * 43758.5453;
  return x - Math.floor(x);
}

/** A decaying shake after an impact, in pixels. */
export function shake(frame: number, at: number, amp: number, frames = 12): { x: number; y: number } {
  const t = frame - at;
  if (t < 0 || t > frames) return { x: 0, y: 0 };
  const k = (1 - t / frames) ** 2;
  return { x: (rand(at * 7 + t) - 0.5) * 2 * amp * k, y: (rand(at * 13 + t * 3) - 0.5) * 2 * amp * k };
}

/** How many characters of a text are typed by a frame. */
export function typed(frame: number, start: number, chars: number, cps: number, fps: number): number {
  return Math.max(0, Math.min(chars, Math.floor(((frame - start) / fps) * cps)));
}
