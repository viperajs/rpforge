// Forge, the site's helper (components/buddy/ForgeBuddy.tsx): a small orange
// blacksmith-bot drawn on a 16×16 pixel grid. An original drawing — no image
// file, nothing traced. Each part is a layer of rows, one character a pixel
// ('.' is empty), and a mood is a set of layers: some always shown, and at
// most two that take turns (a wave, a hammer swing). Pure, so node's test
// runner covers it (tests/forgeBuddy.test.mjs).

export const GRID = 16;

/** The palette, one character a colour. */
export const PALETTE: Record<string, string> = {
  o: '#f97316', // body (the site's accent)
  O: '#c2410c', // body, shaded
  h: '#fdba74', // body, lit
  k: '#121216', // visor, tablet screen
  d: '#52525b', // legs, feet, antenna
  e: '#67e8f9', // eyes
  y: '#facc15', // antenna light, sparks
  w: '#fff7ed', // white-hot spark
  g: '#d4d4d8', // hands, hammer head
  G: '#71717a', // hammer head, tablet frame
  b: '#92400e', // apron, hammer handle
  B: '#78350f', // apron pocket
  c: '#4ade80', // code lines, the check
  r: '#f87171', // eyes when a run failed
  m: '#71717a', // smoke
  s: 'rgba(249, 115, 22, 0.22)', // the forge's glow on the floor
};

/** A layer: its first row, then its rows top to bottom ('/' between rows,
 * trailing dots left out). */
const L = (y: number, rows: string) => ({ y, rows: rows.split('/') });

export const LAYERS = {
  glow: L(15, '...ssssssssss'),
  body: L(1, [
    '........d',
    '....hhoooooo',
    '...hooooooooO',
    '...okkkkkkkkO',
    '...okkkkkkkkO',
    '...okkkkkkkkO',
    '...okkkkkkkkO',
    '...oooooooooO',
    '...oobbbbbboO',
    '...oobBBBBboO',
    '...OObbbbbbOO',
    '....dd....dd',
    '...ddd....ddd',
  ].join('/')),
  tip: L(0, '........y'),
  tipRed: L(0, '........r'),
  eyes: L(5, '.....ee..ee/.....ee..ee'),
  // Drawn over the eyes for a blink: only their bottom row stays lit.
  lids: L(5, '.....kk..kk'),
  eyesHappy: L(5, '.....e....e/....e.e..e.e'),
  eyesX: L(5, '....r.r..r.r/.....r....r/....r.r..r.r'),
  mouthA: L(7, '.......ee'),
  mouthB: L(7, ''),
  armL: L(8, '..d/..d/..g'),
  waveA: L(5, '..g/..d/..d/..d'),
  waveB: L(5, 'g/.d/.d/..d'),
  hammerRest: L(8, '.............d/.............d/..............g/..............b/..............b/.............GgG'),
  hammerUp: L(2, '............GgG/.............b/.............b/.............g/.............d/.............d/.............d'),
  hammerStrike: L(7, '..........G/..........gbbg/..........G..d'),
  sparks: L(4, '.............w/...........y...y/..............y/...........w'),
  tablet: L(8, '...GGGGGGG/...GkkkkkG/...GkkkkkG/...GkkkkkG/...GGGGGGG'),
  // Six rows of code that repeat every three: scrolled up a row at a time
  // inside the tablet's screen (x 4–8, y 9–11), it loops without a seam.
  code: L(9, '....cco.c/.....ccc/....oc.cc/....cco.c/.....ccc/....oc.cc'),
  check: L(1, '...............c/............c.c/.............c'),
  smokeA: L(0, '..........m/.........m'),
  smokeB: L(0, '...........m/..........m'),
} as const;

export type LayerId = keyof typeof LAYERS;

/** Back to front: whatever a mood shows is drawn in this order. */
export const ORDER: LayerId[] = [
  'glow', 'body', 'tip', 'tipRed', 'eyes', 'lids', 'eyesHappy', 'eyesX', 'mouthA', 'mouthB', 'armL', 'waveA', 'waveB',
  'tablet', 'code', 'hammerRest', 'hammerUp', 'hammerStrike', 'sparks', 'check', 'smokeA', 'smokeB',
];

/** The helper's moods (lib/forgeBuddy.ts decides which one is on). */
export type Mood = 'idle' | 'hover' | 'talking' | 'working' | 'done' | 'error';

/** What a mood draws. `still`: always shown; `a`/`b`: take turns every half
 * `period` (ms); `blink`: the lids close now and then; `bob`: the bot rises a
 * pixel and settles; `scroll`: the tablet's code moves up. With reduced
 * motion nothing moves: `a` is drawn still and `b` is left out. */
export interface SpriteSpec {
  still: LayerId[];
  a: LayerId[];
  b: LayerId[];
  period: number;
  blink: boolean;
  bob: boolean;
  scroll: boolean;
}

const BASE: LayerId[] = ['glow', 'body', 'tip', 'eyes'];

const SPECS: Record<Mood, SpriteSpec> = {
  idle: { still: [...BASE, 'armL', 'hammerRest'], a: [], b: [], period: 0, blink: true, bob: true, scroll: false },
  hover: { still: [...BASE, 'hammerRest'], a: ['waveA'], b: ['waveB'], period: 500, blink: false, bob: false, scroll: false },
  talking: { still: [...BASE, 'armL', 'hammerRest'], a: ['mouthA'], b: ['mouthB'], period: 560, blink: true, bob: false, scroll: false },
  working: { still: [...BASE, 'armL', 'tablet', 'code'], a: ['hammerUp'], b: ['hammerStrike', 'sparks'], period: 720, blink: false, bob: false, scroll: true },
  done: { still: ['glow', 'body', 'tip', 'eyesHappy', 'waveA', 'hammerRest', 'check'], a: [], b: [], period: 0, blink: false, bob: true, scroll: false },
  error: { still: ['glow', 'body', 'tipRed', 'eyesX', 'armL', 'hammerRest'], a: ['smokeA'], b: ['smokeB'], period: 1400, blink: false, bob: false, scroll: false },
};

const ordered = (ids: LayerId[]) => ORDER.filter((id) => ids.includes(id));

/** What `mood` draws, with or without motion. */
export function spriteFor(mood: Mood, reduced: boolean): SpriteSpec {
  const s = SPECS[mood];
  if (!reduced) return { ...s, still: ordered(s.still), a: ordered(s.a), b: ordered(s.b) };
  return { still: ordered([...s.still, ...s.a]), a: [], b: [], period: 0, blink: false, bob: false, scroll: false };
}

/** One SVG path per colour for a layer: each run of same-coloured pixels in
 * a row is one rectangle (`M x y h n v1 h-n z`). */
export function layerPaths(id: LayerId): { fill: string; d: string }[] {
  const { y: top, rows } = LAYERS[id];
  const byColour = new Map<string, string>();
  rows.forEach((row, i) => {
    const y = top + i;
    let x = 0;
    while (x < row.length) {
      const ch = row[x];
      let n = 1;
      while (row[x + n] === ch) n++;
      if (ch !== '.') byColour.set(ch, `${byColour.get(ch) ?? ''}M${x} ${y}h${n}v1h-${n}z`);
      x += n;
    }
  });
  return [...byColour].map(([ch, d]) => ({ fill: PALETTE[ch], d }));
}
