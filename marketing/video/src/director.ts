// What the mascot does at every frame: where it is, where its hands are, where
// it looks, how it feels, and the mouth shape the voice asks for. A pure
// function of the frame, built from keyframes around the cues in timing.ts.
import { bump, clamp, decay, key, keySpan, lerp, noise, seg, vlerp, type Key, type Vec, ease } from './lib/math';
import type { Mouth, Pose } from './components/Mascot';
import { CONV, END, FIX, GEN, HOME } from './layout';
import { CUE, CUT, WORDS, loudness, wordAt } from './timing';
import { FPS } from './theme';

// ── The mouth. Each spoken character asks for a shape; the voice's loudness
// says how far it opens.
const SHAPES: Record<string, [number, number]> = {
  rest: [40, 4.5], M: [36, 3.5], A: [46, 32], E: [58, 17], O: [32, 30], U: [22, 22], F: [44, 9], C: [44, 13],
};
const BY_LETTER: Record<string, string> = {
  a: 'A', e: 'E', i: 'E', o: 'O', u: 'U', y: 'E', b: 'M', m: 'M', p: 'M', f: 'F', v: 'F', w: 'U', q: 'U',
};
// A letter said by its name ("R P", "E S X"): the shape it starts and ends on.
const BY_NAME: Record<string, [string, string]> = {
  R: ['A', 'A'], P: ['M', 'E'], E: ['E', 'E'], S: ['E', 'C'], X: ['E', 'C'], Q: ['C', 'U'], B: ['M', 'E'], M: ['E', 'M'],
};
function shapeAt(sec: number): string {
  for (const w of WORDS) {
    if (sec < w.start - 0.02 || sec > w.end + 0.02) continue;
    for (const [c, a, b] of w.chars) {
      if (sec < a || sec > b) continue;
      const spelled = BY_NAME[c] && (/^[A-Z]{2,}\W?$/.test(w.said.split(/[\s-]/).find((part) => part.includes(c)) ?? ''));
      if (spelled || (c === 'M' && w.said.includes('-M'))) return BY_NAME[c][(sec - a) / (b - a || 1) < 0.55 ? 0 : 1];
      return BY_LETTER[c.toLowerCase()] ?? (/[a-z]/i.test(c) ? 'C' : 'rest');
    }
    return 'C';
  }
  return 'rest';
}
function mouthAt(f: number, mood: number): Mouth {
  const sec = f / FPS;
  let w = 0;
  let h = 0;
  for (const [dt, k] of [[-0.035, 0.25], [0, 0.5], [0.035, 0.25]] as const) {
    const [sw, sh] = SHAPES[shapeAt(sec + dt)];
    w += sw * k;
    h += sh * k;
  }
  const loud = clamp(loudness(f) * 1.7);
  const open = h > 6 ? lerp(5, h, 0.28 + 0.72 * loud) : h;
  const talking = clamp(loud * 3);
  return { w, h: open, smile: lerp(mood >= 0 ? 0.55 + mood * 0.7 : mood * 1.1, 0.25 + mood * 0.3, talking) };
}

// ── Keyframes.
const T = CUE.tap;
const G = CUE.grab;
const D = CUE.drop;
const X = CUE.hit;
const M = CUE.morph;
const E = CUT.end;
const L = CUE.leave;

/** Where it hangs to strike the mark: to its left, under its centre. */
const STRIKE: Vec = [END.mark[0] - 278, END.mark[1] + 202];
const POS: Key<Vec>[] = [
  [5, [300, 2460]],
  [18, HOME, 's'],
  [60, HOME],
  [66, [300, 1556], 'io'],
  [75, [300, 1496], 'o'],
  [84, HOME, 'io'],
  [94, HOME],
  [109, [652, 1368], 'io'],
  [T - 3, [648, 1396], 'io'],
  [T, [656, 1356], 'o'],
  [T + 6, [662, 1382], 'io'],
  [T + 24, [782, 1532], 'io'],
  [188, [782, 1532]],
  [205, HOME, 'io'],
  [G - 3, HOME],
  [G + 3, [308, 1474], 'io'],
  [D, [332, 1350], 'io'],
  [D + 7, [480, 1372], 'io'],
  [X - 3, [472, 1338], 'o'],
  [X, [490, 1380], 'i'],
  [X + 4, [482, 1366], 'o'],
  [X + 17, HOME, 'io'],
  [M - 12, HOME],
  [M - 4, [300, 1566], 'io'],
  [M, [300, 1512], 'i'],
  [M + 3, [300, 1520], 'o'],
  [M + 15, HOME, 'io'],
  // The leap: a crouch, then up the left side in five frames to strike the mark.
  [E - 13, HOME],
  [E - 7, [300, 1576], 'io'],
  [E - 2, [STRIKE[0] - 14, STRIKE[1] - 30], 'o'],
  [E, STRIKE, 'i'],
  [E + 2, [STRIKE[0] - 6, STRIKE[1] - 6], 'o'],
  // The blow throws it off the left edge; it comes back up under the logo.
  [E + 9, [-300, STRIKE[1] + 170], 'i'],
  [E + 13, [-300, STRIKE[1] + 170]],
  [E + 14, [540, 2160]],
  [E + 16, [540, 2160]],
  [E + 24, [END.mascot[0], END.mascot[1] - 30], 'o'],
  [E + 31, END.mascot, 'io'],
  [L - 5, END.mascot],
  [L, [540, 1500], 'io'],
  [L + 9, [540, 2460], 'i'],
];
const SIZE: Key<number>[] = [[190, 1.2], [205, 1, 'io'], [E - 8, 1], [E - 2, 1.15, 'io'], [E + 12, 1.15], [E + 14, 1.05]];

type HK = { rel?: Vec; abs?: Vec };
const rel = (x: number, y: number): HK => ({ rel: [x, y] });
const abs = (v: Vec, dx = 0, dy = 0): HK => ({ abs: [v[0] + dx, v[1] + dy] });
const IDLE_R = rel(122, -98);
const IDLE_L = rel(-122, -98);
const CANT = wordAt('hook', 5);
const WHOLE = wordAt('describe', 10);

const HAND_R: Key<HK>[] = [
  [0, IDLE_R],
  [CANT - 2, IDLE_R],
  [CANT + 5, rel(166, -226), 'b'],
  [62, rel(166, -226)],
  [70, IDLE_R, 'io'],
  [T - 10, IDLE_R],
  [T - 3, rel(70, -128), 'io'],
  [T, abs(GEN.button, 64, 22), 'o5'],
  [T + 3, abs(GEN.button, 64, 22)],
  [T + 10, IDLE_R, 'io'],
  [G - 5, IDLE_R],
  [G + 2, abs(FIX.strip, -150, 44), 'o'],
  // (while it carries the strip the hand follows it: see poseAt)
  [D + 1, abs(FIX.textarea, -150, 44)],
  [D + 5, rel(-6, -250), 'io'],
  [X - 4, rel(30, -372), 'o'],
  [X - 3, rel(30, -372)],
  [X, rel(158, -232), 'i'],
  [X + 2, rel(158, -232)],
  [X + 8, rel(140, -196), 'o'],
  [CUE.fixed - 5, rel(140, -150), 'io'],
  [CUE.fixed, rel(152, -338), 'b'],
  [CUT.convert - 4, rel(152, -338)],
  [CUT.convert + 6, rel(140, -150), 'io'],
  [M - 12, rel(140, -150)],
  [M - 4, rel(118, -44), 'io'],
  [M, rel(128, -340), 'i'],
  [M + 2, rel(128, -340)],
  [M + 11, rel(140, -150), 'o'],
  [E - 13, rel(140, -150)],
  [E - 6, rel(30, -468), 'io'],
  [E - 3, rel(30, -468)],
  [E, rel(124, -272), 'i'],
  [E + 2, rel(124, -272)],
  [E + 9, rel(150, -200), 'o'],
  [E + 14, IDLE_R],
  [CUE.urlDot + 16, IDLE_R],
  [CUE.urlDot + 22, rel(170, -300), 'b'],
  [L - 4, rel(170, -300)],
  [L + 2, IDLE_R, 'io'],
];
const HAND_L: Key<HK>[] = [
  [0, IDLE_L],
  [CANT - 2, IDLE_L],
  [CANT + 5, rel(-166, -226), 'b'],
  [62, rel(-166, -226)],
  [70, IDLE_L, 'io'],
  [WHOLE - 14, IDLE_L],
  [WHOLE - 6, rel(-176, -214), 'b'],
  [186, rel(-176, -214)],
  [194, IDLE_L, 'io'],
  [X - 4, IDLE_L],
  [X - 2, rel(-150, -200), 'o'],
  [X, rel(-96, -70), 'i'],
  [X + 10, IDLE_L, 'io'],
  [CUE.fixed - 4, IDLE_L],
  [CUE.fixed + 1, rel(-158, -250), 'b'],
  [CUT.convert - 4, rel(-158, -250)],
  [CUT.convert + 6, IDLE_L, 'io'],
  [CUE.converted - 2, IDLE_L],
  [CUE.converted + 4, rel(-160, -246), 'b'],
  [E - 18, rel(-160, -246)],
  [E - 10, IDLE_L, 'io'],
  [CUE.urlDot - 6, IDLE_L],
  [CUE.urlDot + 2, rel(-128, -338), 'b'],
  [CUE.urlDot + 30, rel(-128, -338)],
  [L, IDLE_L, 'io'],
];
/** Hammer angle (0 = up) and whether it is in the hand. */
const HAMMER: Key<number>[] = [
  [D + 5, -28],
  [X - 4, -58, 'o'],
  [X - 3, -58],
  [X, 120, 'i'],
  [X + 2, 120],
  [X + 8, 62, 'o'],
  [CUE.fixed - 5, 24, 'io'],
  [CUE.fixed, -12, 'b'],
  [CUT.convert - 4, -12],
  [CUT.convert + 6, 24, 'io'],
  [M - 12, 24],
  [M - 4, 142, 'io'],
  [M, 86, 'i'],
  [M + 2, 86],
  [M + 11, 30, 'o'],
  [E - 13, 30],
  [E - 6, -56, 'io'],
  [E - 3, -56],
  [E, 116, 'i'],
  [E + 2, 116],
  [E + 8, 58, 'o'],
];
// (it goes back on its back while the mascot is out of frame)
const HAMMER_ON: Key<number>[] = [[D + 4, 0], [D + 7, 1, 'o'], [E + 11, 1], [E + 13, 0]];

const LOOK: Key<Vec>[] = [
  [5, [0, -0.2]], [16, [0.35, -0.95], 'o'], [28, [0.35, -0.95]], [34, [0, 0]], [62, [0, 0]],
  [70, [0.4, -0.8]], [96, [0.5, -0.85]], [T, [0.45, -1]], [T + 16, [-0.85, -0.45]], [WHOLE - 6, [-0.85, -0.45]],
  [WHOLE + 2, [0, 0]], [192, [0, 0]], [204, [0.5, -0.85]], [211, [0.95, 0.15]], [221, [0.95, 0.15]],
  [G, [0.5, -0.8]], [D, [0.2, -1]], [D + 7, [0.85, 0.5]], [X + 6, [0.85, 0.5]], [X + 13, [0.45, -0.95]],
  [CUE.fixed + 5, [0, 0]], [CUT.convert, [0, 0]], [CUT.convert + 9, [0.45, -1]], [M + 8, [0.45, -1]],
  [CUE.converted, [0, 0]], [E - 16, [0, 0]], [E - 8, [0.6, -0.6]], [E + 8, [0.7, 0.2]], [E + 16, [0, -0.9]], [E + 27, [0, -0.5]], [E + 34, [0, 0]],
  [CUE.urlDot, [0, 0]], [CUE.urlDot + 5, [0, -1]], [CUE.urlDot + 15, [0, -1]], [CUE.urlDot + 21, [0, 0]],
];
const MOOD: Key<number>[] = [
  [5, -0.4], [16, -1], [30, -1], [40, -0.45], [62, -0.45], [72, 0], [T + 6, 0], [T + 14, 0.35], [WHOLE - 4, 0.35],
  [WHOLE + 2, 1], [190, 1], [199, -0.9], [G + 2, -0.7], [D + 4, 0], [X + 4, 0], [CUE.fixed - 2, 0.2], [CUE.fixed + 2, 1],
  [CUT.convert - 2, 1], [CUT.convert + 4, 0], [CUE.converted - 3, 0], [CUE.converted + 2, 1], [E - 16, 1], [E - 10, 0],
  [E + 20, 0.3], [CUE.urlDot + 18, 0.3], [CUE.urlDot + 23, 1],
];
const WIDE: number[] = [17, 199, M + 1, E + 1];           // eyes pop
const BLINKS: number[] = [40, 88, 141, 218, 296, 326, 384, 424];
const LANDINGS: [number, number][] = [[17, 0.2], [T, 0.1], [X, 0.24], [M, 0.2], [E, 0.24], [E + 24, 0.13]];
// Words the body leans into.
const EMPHASIS: number[] = [
  wordAt('hook', 2), CANT, wordAt('describe', 3), WHOLE, wordAt('fix', 1), wordAt('fix', 7),
  wordAt('convert', 0), wordAt('convert', 2), wordAt('convert', 3),
];

/** The red console line while the mascot carries it into the Fix box. */
export function stripAt(f: number): Vec {
  return vlerp(FIX.strip, FIX.textarea, ease.io(seg(f, G + 3, D)));
}

function basePos(f: number): Vec {
  const [a, b, t] = keySpan(POS, f);
  const p = vlerp(a, b, t);
  const settled = seg(f, 20, 24);
  return [p[0] + 3 * noise(f * 0.035, 7) * settled, p[1] + 7 * Math.sin((f / FPS) * Math.PI * 1.3) * settled];
}

function hand(keys: Key<HK>[], f: number, base: Vec, s: number): Vec {
  const [a, b, t] = keySpan(keys, f);
  const place = (k: HK): Vec => k.abs ?? [base[0] + k.rel![0] * s, base[1] + k.rel![1] * s];
  return vlerp(place(a), place(b), t);
}

export function poseAt(f: number): Pose {
  const base = basePos(f);
  const prev = basePos(f - 1.5);
  const vx = (base[0] - prev[0]) / 1.5;
  const vy = (base[1] - prev[1]) / 1.5;
  const s = key(SIZE, f);
  const mood = key(MOOD, f);

  let squash = clamp(Math.abs(vy) * 0.0045, 0, 0.2) - clamp(Math.abs(vx) * 0.002, 0, 0.06);
  for (const [at, amount] of LANDINGS) {
    const t = f - at;
    if (t >= 0 && t < 22) squash -= amount * Math.exp(-t / 3.2) * Math.cos(t * 0.95);
  }
  for (const at of EMPHASIS) {
    const t = f - at;
    if (t >= -2 && t < 14) squash += 0.06 * Math.exp(-Math.max(0, t) / 3.5) * Math.cos(t * 0.8) * seg(t, -2, 0);
  }
  squash += 0.012 * Math.sin((f / FPS) * Math.PI * 1.3 + 1);

  let handR = hand(HAND_R, f, base, s);
  if (f > G + 2 && f < D + 1) {
    const strip = stripAt(f);
    handR = [strip[0] - 150, strip[1] + 44];
  }
  const handL = hand(HAND_L, f, base, s);
  // Hands drift a little with the voice: it talks with them.
  const talk = clamp(loudness(f) * 2.2);
  const gesture = (v: Vec, n: number): Vec => [v[0] + 5 * noise(f * 0.11, n) * talk, v[1] - 9 * talk + 5 * noise(f * 0.13, n + 1) * talk];

  let eye = 1;
  for (const at of BLINKS) eye -= bump(f - at, 5);
  for (const at of WIDE) eye += 0.28 * decay(f - at, 6) * (f >= at ? 1 : 0);

  const look = vlerp(...(keySpan(LOOK, f) as [Vec, Vec, number]));
  const rest = f > D + 7 && f < E + 13 ? 1 : 0;

  return {
    x: base[0], y: base[1], s,
    rot: clamp(vx * 0.42, -16, 16) + 2.2 * noise(f * 0.03, 11),
    squash,
    look,
    eye: clamp(eye, 0.05, 1.3),
    mood,
    mouth: mouthAt(f, mood),
    handL: gesture(handL, 21),
    handR: rest ? handR : gesture(handR, 23),
    hammer: key(HAMMER, f),
    hammerOn: key(HAMMER_ON, f),
    flame: clamp(0.85 + Math.max(0, -vy) * 0.035 + Math.abs(vx) * 0.012, 0.4, 1.7),
    antenna: clamp(-vx * 1.3 + vy * 0.25, -32, 32) + 5 * Math.sin(f * 0.21),
    glow: clamp(decay(f - X, 5) * (f >= X ? 1 : 0) + decay(f - M, 5) * (f >= M ? 1 : 0) + decay(f - E, 5) * (f >= E ? 1 : 0) + talk * 0.4),
    alpha: 1,
    t: f,
  };
}

/** Earlier poses to smear the hammer with, while it moves fast. */
export function hammerGhosts(f: number): Pose[] {
  const now = poseAt(f);
  if (now.hammerOn < 0.9) return [];
  const before = poseAt(f - 1);
  const turn = Math.abs(now.hammer - before.hammer);
  const move = Math.hypot(now.handR[0] - before.handR[0], now.handR[1] - before.handR[1]);
  if (turn < 14 && move < 40) return [];
  return [0.2, 0.4, 0.6, 0.8].map((d) => poseAt(f - d));
}

export const IMPACTS: { f: number; at: Vec; power: number }[] = [
  { f: X, at: [FIX.file[0] - 8, FIX.file[1] - 86], power: 1 },
  { f: M, at: [CONV.word[0], CONV.word[1] + 86], power: 0.9 },
  { f: E, at: [END.mark[0] - 30, END.mark[1] - 60], power: 1.2 },
];
