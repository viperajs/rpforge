/**
 * Every time in the ejection short comes from the recorded take: the voice's
 * per-character timings (public/ejection/vo/ejection-vo.DRAFT.json, written by
 * scripts/ejection/align.mjs) mapped through the cut (src/ejection/cut.json,
 * written by scripts/ejection/place.mjs). Scene cuts, every visual cue and the
 * captions are word times, so a new take moves them with it.
 */
import take from '../../public/ejection/vo/ejection-vo.DRAFT.json';
import cut from './cut.json';
import captions from './captions.json';
import { captionTimes, groups, videoWords } from '../kit/words';

export const FPS = 30;
export const DURATION = cut.duration;
export const VO_FILE = 'ejection/vo/ejection-vo.cut.DRAFT.wav';

/** The script's words on the video clock (indices as in scripts/ejection/script.mjs):
 *  0 How 1 does 2 a 3 fighter 4 pilot 5 escape 6 a 7 falling 8 jet? | 9 The 10 pilot 11 pulls 12 a 13 handle
 *  14 between 15 their 16 knees. | 17 The 18 canopy 19 blows 20 off. | 21 A 22 rocket 23 under 24 the 25 seat
 *  26 fires, 27 throwing 28 the 29 pilot 30 clear 31 of 32 the 33 tail. | 34 A 35 small 36 chute 37 steadies
 *  38 the 39 fall, 40 the 41 seat 42 drops 43 away, 44 and 45 the 46 main 47 parachute 48 opens... |
 *  49 straight 50 to 51 RPForge, 52 where 53 you 54 describe 55 a 56 FiveM 57 script 58 and 59 it 60 gets 61 built. */
export const WORDS = videoWords(take, cut.segments);
if (WORDS.length !== 62) throw new Error(`expected 62 words in the take, found ${WORDS.length}`);
export const ws = (i: number) => WORDS[i].start;
export const we = (i: number) => WORDS[i].end;

/** The scenes, cut on the words. */
export const CUT = {
  hook: 0,
  cockpit: ws(9),    // "The pilot pulls a handle between their knees."
  canopy: ws(17),    // "The canopy blows off."
  rocket: ws(21),    // "A rocket under the seat fires,"
  diagram: ws(27),   // "throwing the pilot clear of the tail." (the side-view diagram)
  descent: ws(34),   // "A small chute steadies the fall, the seat drops away, and the main parachute opens..."
  brand: ws(49),     // "straight to RPForge" — the pivot, no pause
  end: DURATION,
};

/** What happens on which word. */
export const CUE = {
  falling: ws(7),
  reach: ws(10), grip: ws(11), pull: ws(13), pulled: we(16),
  bang: ws(19),
  ignite: ws(26), clear: ws(30), tail: we(33),
  drogue: ws(36), steady: ws(37), seatAway: ws(42), mainOut: ws(46), mainOpen: ws(48),
  logo: ws(51), card: ws(52), typeFrom: ws(54), typeTo: we(57), ready: ws(61),
};

/** Scenes 1–5: one to three words at a time, lowercase; scene 6 the brand groups, uppercase
 *  (src/ejection/captions.json, which scripts/ejection/check.mjs reads too). */
export const CAPTIONS = groups(captions.groups as [number, number][], captions.firstLoud);
export const CAPTION_TIMES = captionTimes(CAPTIONS, WORDS, DURATION);
