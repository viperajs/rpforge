export const FPS = 30;
const s = (sec: number) => Math.round(sec * FPS);

// Scene starts and lengths (frames), 50 s in all.
export const SCENES = {
  hook: { from: 0, dur: s(4) },
  theirs: { from: s(4), dur: s(16) },
  ours: { from: s(20), dur: s(20) },
  table: { from: s(40), dur: s(6) },
  cta: { from: s(46), dur: s(4) },
};
export const DURATION = s(50);

// Another AI generator: the footage plays, then freezes for the three bugs.
export const THEIRS = { freeze: s(5), bug0: s(5.5), bugDur: s(3.5) };

// RPForge AI: one cut per clip (frames into the scene) and where in each clip it starts / how fast.
export const OURS = [
  { clip: 'lockpick', from: 0, dur: s(4.5), trim: 0, rate: 1.3, stage: 0, label: 'stages' },
  { clip: 'weld', from: s(4.5), dur: s(4), trim: 0.1, rate: 1.22, stage: 1, label: 'verified' },
  { clip: 'wire', from: s(8.5), dur: s(3.5), trim: 0.4, rate: 1.0, stage: 2, label: 'verified' },
  { clip: 'keypad', from: s(12), dur: s(4.5), trim: 0, rate: 1.38, stage: 3, label: 'money' },
  { clip: 'board', from: s(16.5), dur: s(3.5), trim: 1.1, rate: 1.2, stage: 4, label: 'validated' },
] as const;
