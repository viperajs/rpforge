// "GTA 6 is out. Your FiveM city just went quiet." — the timeline, every word
// that is drawn on screen and when each word lands.
//
// Captions are written line by line; *stars* mark the accent colour. Change
// the wording here and nowhere else.
//
// The scenes follow the voice-over (assets/vo/gta6-quiet-city.mp3), sentence by
// sentence, and each caption word has a cue: the second it is spoken at. When
// the voice-over is replaced by another recording, the cues and the scene
// starts below are what has to be re-timed (see README, "Voice-over").

export const FPS = 30;
export const DURATION = 600; // 20.0 s

const f = (seconds: number): number => Math.round(seconds * FPS);

// Captions land a touch before the voice says the word.
const LEAD_FRAMES = 2;

// Cues in seconds on the voice-over -> frames inside a scene.
export const cueFrames = (cues: number[], sceneFrom: number): number[] =>
  cues.map((seconds) => f(seconds) - sceneFrom - LEAD_FRAMES);

const scene = (fromSeconds: number, toSeconds: number) => ({
  from: f(fromSeconds),
  duration: f(toSeconds) - f(fromSeconds),
});

//                                         the voice says
export const SCENES = {
  hook: scene(0, 3.45), //                  "GTA 6 is out on consoles. Not on PC."
  players: scene(3.45, 7.73), //            "FiveM is still GTA V, and your city just went quiet."
  job: scene(7.73, 10.13), //               "Ship one new job before they come back."
  plan: scene(10.13, 15.9), //              "Describe it in plain English at rpforge.co. Planning is free. You pay when you hit Generate."
  files: scene(15.9, 18), //                "Check it on a dev server first."
  end: scene(18, 20), //                    (no voice)
} as const;

export const TITLE = {
  first: 'GTA 6 is out.',
  second: ['Your FiveM city', 'just went quiet.'],
};

export const HOOK = {
  first: {lines: ['GTA 6 is out.'], cues: [0.1, 0.58, 0.98, 1.14]},
  second: {lines: ['*Not on PC.*'], cues: [2.458, 2.658, 2.778]},
};

export const PLAYERS = {
  caption: {lines: ['FiveM is still', '*GTA V.*'], cues: [3.633, 4.113, 4.273, 4.593, 5.153]},
  // "...and your city just went quiet.": the slots go grey while this is said.
  quietFrom: 5.3,
  quietTo: 7.25,
};

export const JOB = {
  caption: {
    lines: ['Ship *one new job*', 'before they', 'come back.'],
    cues: [7.879, 8.199, 8.439, 8.599, 8.959, 9.159, 9.319, 9.639],
  },
};

// Three captions share the Plan step footage, one after another. Each is on
// screen from `from` (seconds) until the next one.
export const PLAN_CAPTIONS = [
  {
    from: 10.13,
    lines: ['Describe the job', 'in *plain English.*'],
    cues: [10.224, 10.624, 10.704, 10.864, 11.024, 11.264],
  },
  {
    from: 12.55,
    lines: ['Edit the plan.', '*Planning is free.*'],
    cues: [12.62, 12.74, 12.86, 13.295, 13.615, 13.855],
  },
  {
    from: 14.48,
    lines: ['You pay when', 'you hit *Generate.*'],
    cues: [14.566, 14.726, 14.966, 15.086, 15.206, 15.366],
  },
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

export const FILES_CAPTION = {
  lines: ['Check it on a', '*dev server* first.'],
  cues: [16.085, 16.285, 16.365, 16.485, 16.645, 16.805, 17.125],
};

export const END = {
  url: 'rpforge.co',
  line: '1 free credit after email verification',
};

// Optional assets, relative to assets/.
export const VOICE_OVER = 'vo/gta6-quiet-city.mp3';
export const PLAN_RECORDING = 'rec/plan-step.mp4';
