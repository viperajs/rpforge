/**
 * Every time in the short comes from the recorded take: the voice's
 * per-character timings (public/vo/forge-vo.DRAFT.json, written by
 * scripts/vo.mjs) mapped through the cut (src/cut.json). Scene cuts, hammer
 * strikes and captions are all word times, so a new take moves them with it.
 */
import take from '../public/vo/forge-vo.DRAFT.json';
import cut from './cut.json';

export const FPS = 30;
export const DURATION = cut.duration; // seconds
export const VO_FILE = 'vo/forge-vo.cut.DRAFT.wav';
export const VO_TIMING = 'vo/forge-vo.DRAFT.json';

type Seg = (typeof cut.segments)[number];

// The segment a moment of the take belongs to: the one it falls in, or the
// nearest when the API's times run a little wide of the audible speech.
function segmentOf(t: number): Seg {
  let best = cut.segments[0], d = Infinity;
  for (const s of cut.segments) {
    const g = t < s.from ? s.from - t : t >= s.to ? t - s.to : 0;
    if (g < d) { best = s; d = g; }
  }
  return best;
}
const onVideo = (t: number, s: Seg) => s.at + (Math.min(Math.max(t, s.from), s.to) - s.from) / s.rate;

export type Word = { text: string; start: number; end: number };

// The spoken words, on the video's clock. The take spells the two names as
// they are said ("R P Forge", "Five M"); the captions put them back together.
const spoken: Word[] = [];
{
  const re = /\S+/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(take.text))) {
    const a = take.start[m.index], b = take.end[m.index + m[0].length - 1], s = segmentOf(a);
    spoken.push({ text: m[0], start: onVideo(a, s), end: onVideo(b, s) });
  }
}
export const WORDS: Word[] = [];
for (let i = 0; i < spoken.length; i++) {
  const w = spoken[i];
  if (w.text === 'R' && spoken[i + 1]?.text === 'P' && spoken[i + 2]?.text.startsWith('Forge')) {
    WORDS.push({ text: 'RP' + spoken[i + 2].text, start: w.start, end: spoken[i + 2].end }); i += 2;
  } else if (w.text === 'Five' && spoken[i + 1]?.text === 'M') {
    WORDS.push({ text: 'FiveM', start: w.start, end: spoken[i + 1].end }); i += 1;
  } else WORDS.push(w);
}
/** When word i starts / ends (seconds). The indices follow scripts/vo.mjs's SCRIPT:
 *  0 When 1 a 2 blacksmith 3 forges 4 a 5 sword, 6 the 7 steel 8 is 9 heated 10 until 11 it 12 glows 13 orange.
 *  14 Then 15 it's 16 hammered 17 flat, 18 folded, 19 and 20 hammered 21 again, 22 to 23 push 24 the 25 weak
 *  26 spots 27 out. 28 Then 29 the 30 blade 31 is 32 plunged 33 into 34 oil, 35 and 36 it 37 hardens 38 in
 *  39 seconds... 40 straight 41 out 42 of 43 RPForge, 44 where 45 you 46 describe 47 a 48 FiveM 49 script
 *  50 and 51 it 52 gets 53 built. */
export const ws = (i: number) => WORDS[i].start;
export const we = (i: number) => WORDS[i].end;
if (WORDS.length !== 54) throw new Error(`expected 54 words in the take, found ${WORDS.length}`);

/** The scenes, cut on the words — src/cut.json places the take so these land
 *  on the brief's 3 / 8 / 12 / 16.5 s. */
export const CUT = {
  forge: 0,
  anvil: ws(9),           // "heated" (3.0 s): the glowing bar is on the anvil
  diagram: ws(22),        // "to push the weak spots out" (8.0 s)
  quench: ws(28),         // "Then the blade is plunged" (12.0 s)
  brand: ws(40),          // "straight out of RPForge" (16.5 s) — the pivot, no pause
  end: DURATION,
};

/** Hammer strikes in scene 2, on a steady beat: the beat is a quarter of the time
 *  between the two "hammered"s, so both land on a strike (and so does "flat");
 *  it runs from soon after the cut to just before the diagram, resting while the
 *  bar folds over on "folded". The hit sound plays on every strike.
 *  FOLD_AT is the strike that comes right after the fold. */
export const FOLD = { start: ws(18) - 0.05, end: ws(18) + 0.42 };
export const BEAT = (ws(20) - ws(16)) / 4;
export const STRIKES: number[] = [];
for (let k = -8; k < 12; k++) {
  const s = ws(16) + k * BEAT;
  if (s < CUT.anvil + 0.6 || s > CUT.diagram - 0.25) continue;
  if (s > FOLD.start - 0.12 && s < FOLD.end + 0.1) continue;
  STRIKES.push(s);
}
export const FOLD_AT = STRIKES.findIndex(s => s > FOLD.end);

export type CaptionGroup = { words: number[]; loud: boolean };
const g = (a: number, b: number, loud = false): CaptionGroup => ({ words: Array.from({ length: b - a + 1 }, (_, k) => a + k), loud });
/** Scenes 1–4: one to three words at a time, lowercase. Scene 5: the brand groups, uppercase. */
export const CAPTIONS: CaptionGroup[] = [
  g(0, 1), g(2, 2), g(3, 5), g(6, 7), g(8, 9), g(10, 11), g(12, 13),
  g(14, 15), g(16, 17), g(18, 18), g(19, 20), g(21, 21),
  g(22, 23), g(24, 26), g(27, 27),
  g(28, 30), g(31, 32), g(33, 34), g(35, 36), g(37, 37), g(38, 39),
  g(40, 42, true), g(43, 43, true), g(44, 46, true), g(47, 49, true), g(50, 53, true),
];
/** When each group is on screen: from its first word until the next group starts
 *  (or a moment after its last word, across a long pause). */
export const CAPTION_TIMES = CAPTIONS.map((c, k) => {
  const start = ws(c.words[0]) - 0.04, last = we(c.words[c.words.length - 1]);
  const next = CAPTIONS[k + 1] ? ws(CAPTIONS[k + 1].words[0]) - 0.04 : DURATION;
  return { start, end: next - last > 0.6 ? last + 0.4 : next };
});
