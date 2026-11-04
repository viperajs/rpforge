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

// ---------------------------------------------------------------- the short (9:16, 30 s)
// A split-screen hook that says what is wrong in the first second, the bugs at
// 3 s each, our cuts at about twice the speed, a shorter table and end card.
export type Cut = { clip: string; from: number; dur: number; trim: number; rate: number; stage: number; label: 'stages' | 'verified' | 'money' | 'validated' };
export const SHORT_SCENES = {
  hook: { from: 0, dur: s(3) },
  theirs: { from: s(3), dur: s(9) },
  ours: { from: s(12), dur: s(10.5) },
  table: { from: s(22.5), dur: s(4) },
  cta: { from: s(26.5), dur: s(3.5) },
};
export const SHORT_DURATION = s(30);
// Already frozen (the hook played it), the bugs straight away.
export const THEIRS_SHORT = { freeze: 0, bug0: 0, bugDur: s(3) };
// Each cut ends after its mini-game is won: lockpick's 4th pin at 5.5 s, the weld's 5th seam at 4.8 s,
// the wire cut at 2.6 s, the keypad typed by 4.25 s and the payout on the board at 4.9 s.
export const OURS_SHORT: Cut[] = [
  { clip: 'lockpick', from: 0, dur: s(2.2), trim: 1.2, rate: 2.0, stage: 0, label: 'stages' },
  { clip: 'weld', from: s(2.2), dur: s(1.8), trim: 0.6, rate: 2.5, stage: 1, label: 'verified' },
  { clip: 'wire', from: s(4.0), dur: s(1.6), trim: 1.6, rate: 1.0, stage: 2, label: 'verified' },
  { clip: 'keypad', from: s(5.6), dur: s(2.6), trim: 2.2, rate: 1.4, stage: 3, label: 'money' },
  { clip: 'board', from: s(8.2), dur: s(2.3), trim: 1.0, rate: 1.4, stage: 4, label: 'validated' },
];
