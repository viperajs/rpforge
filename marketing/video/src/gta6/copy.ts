// "GTA 6 is out. Your FiveM city just went quiet." — the timeline and every
// word that is drawn on screen. Captions are written line by line; *stars*
// mark the accent colour. Change the wording here and nowhere else.

export const FPS = 30;
export const DURATION = 600; // 20.0 s

const s = (seconds: number): number => Math.round(seconds * FPS);

export const SCENES = {
  hook: {from: s(0), duration: s(2)},
  players: {from: s(2), duration: s(2.5)},
  job: {from: s(4.5), duration: s(3.5)},
  plan: {from: s(8), duration: s(7)},
  files: {from: s(15), duration: s(3)},
  end: {from: s(18), duration: s(2)},
} as const;

export const TITLE = {
  first: 'GTA 6 is out.',
  second: ['Your FiveM city', 'just went quiet.'],
};

export const HOOK = {
  first: 'GTA 6 is out.',
  second: '*Not on PC.*',
};

export const PLAYERS_CAPTION = ['FiveM is still', '*GTA V.*'];

export const JOB_CAPTION = ['Ship *one new job*', 'before they', 'come back.'];

// Three captions share the Plan step footage, one after another.
export const PLAN_CAPTIONS = [
  ['Describe the job', 'in *plain English.*'],
  ['Edit the plan.', '*Planning is free.*'],
  ['You pay when', 'you hit *Generate.*'],
];

export const PLAN_PLACEHOLDER = 'SCREEN REC: Plan step';

export const FILES = [
  'fxmanifest.lua',
  'config.lua',
  'client/main.lua',
  'server/main.lua',
  'html/index.html',
  'README.md',
];

export const FILES_CAPTION = ['Check it on a', '*dev server* first.'];

export const END = {
  url: 'rpforge.co',
  line: '1 free credit after email verification',
};

// Optional assets, relative to assets/.
export const VOICE_OVER = 'vo/gta6-quiet-city.mp3';
export const PLAN_RECORDING = 'rec/plan-step.mp4';
