// Scene lengths of both versions, in frames. Kept free of React and Remotion
// imports so the voice script (scripts/voice.ts) can read them in plain Node.
import {VIDEO} from './theme';

const sec = (s: number) => Math.round(s * VIDEO.fps);

/** Version A — "Pain → solution". */
export const A_SCENES = {
  hook: sec(3),
  pain: sec(7),
  fix: sec(10),
  offer: sec(7),
  cta: sec(3),
};

/** Version B — "Price-first / speed". */
export const B_SCENES = {
  hook: sec(2),
  list: sec(13),
  noSubscription: sec(7),
  builder: sec(5),
  cta: sec(3),
};

const total = (scenes: Record<string, number>) => Object.values(scenes).reduce((a, b) => a + b, 0);

export const A_DURATION = total(A_SCENES);
export const B_DURATION = total(B_SCENES);

export const SCENES = {VersionA: A_SCENES, VersionB: B_SCENES} as const;
export const DURATIONS = {VersionA: A_DURATION, VersionB: B_DURATION} as const;
export type VersionId = keyof typeof SCENES;
