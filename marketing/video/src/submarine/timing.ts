/**
 * Every time in the submarine short comes from the recorded take: the voice's
 * per-character timings (public/submarine/vo/submarine-vo.DRAFT.json, written
 * by scripts/submarine/align.mjs) mapped through the cut
 * (src/submarine/cut.json, written by scripts/submarine/place.mjs). Scene
 * cuts, every visual cue and the captions are word times, so a new take moves
 * them with it.
 */
import take from '../../public/submarine/vo/submarine-vo.DRAFT.json';
import cut from './cut.json';
import captions from './captions.json';
import { captionTimes, groups, videoWords } from '../kit/words';

export const FPS = 30;
export const DURATION = cut.duration;
export const VO_FILE = 'submarine/vo/submarine-vo.cut.DRAFT.wav';

/** The script's words on the video clock (indices as in scripts/submarine/script.mjs):
 *  0 How 1 do 2 sailors 3 escape 4 a 5 sinking 6 submarine? | 7 One 8 at 9 a 10 time, 11 they 12 climb 13 into
 *  14 a 15 small 16 escape 17 chamber 18 and 19 plug 20 their 21 suit 22 into 23 the 24 ship's 25 air 26 supply. |
 *  27 The 28 suit 29 fills 30 up 31 like 32 a 33 balloon. | 34 Then 35 the 36 chamber 37 floods, 38 until 39 the
 *  40 pressure 41 inside 42 equals 43 the 44 sea 45 outside. | 46 The 47 hatch 48 opens, 49 and 50 the 51 sailor
 *  52 rockets 53 to 54 the 55 surface... | 56 straight 57 to 58 RPForge, 59 where 60 you 61 describe 62 a 63 FiveM
 *  64 script 65 and 66 it 67 gets 68 built. */
export const WORDS = videoWords(take, cut.segments);
if (WORDS.length !== 69) throw new Error(`expected 69 words in the take, found ${WORDS.length}`);
export const ws = (i: number) => WORDS[i].start;
export const we = (i: number) => WORDS[i].end;

/** The scenes, cut on the words. */
export const CUT = {
  hook: 0,
  chamber: ws(7),   // "One at a time, they climb into a small escape chamber…"
  inflate: ws(27),  // "The suit fills up like a balloon."
  flood: ws(34),    // "Then the chamber floods…"
  hatch: ws(46),    // "The hatch opens,"
  water: ws(51) - 0.04, // "…the sailor rockets to the surface…" (cut to open water; the hatch shot keeps the open hatch a moment)
  brand: ws(56),    // "straight to RPForge" — the pivot, no pause
  end: DURATION,
};

/** What happens on which word. */
export const CUE = {
  sinking: ws(5),
  climb: ws(11) - 0.15, climbed: we(17),
  reach: ws(18), plugged: we(21), green: ws(26),
  fillFrom: ws(29), fillTo: we(33),
  floodFrom: ws(37), overHead: ws(42), match: we(45),
  spinFrom: ws(46), open: ws(48),
  rockets: ws(52), surface: ws(55),
  logo: ws(58), card: ws(59), typeFrom: ws(61), typeTo: we(64), ready: ws(68),
};

/** Scenes 1–5: one to three words at a time, lowercase; scene 6 the brand groups, uppercase
 *  (src/submarine/captions.json, which scripts/submarine/check-sync.mjs reads too). */
export const CAPTIONS = groups(captions.groups as [number, number][], captions.firstLoud);
export const CAPTION_TIMES = captionTimes(CAPTIONS, WORDS, DURATION);
