// The video's clock. Scene cuts sit on the music's beats; everything the voice
// drives is read from src/data/vo.json, so a new take re-syncs the captions,
// the mouth and the cues. The numbers themselves live in cues.mjs, which the
// audio script reads too.
import { ADDRESS as ADDRESS_TEXT, BEAT as BEAT_FRAMES, CUT as CUTS, beat as beatAt, makeCues } from './cues.mjs';
import vo from './data/vo.json';
import { FPS } from './theme';

export type Word = { line: string; text: string; said: string; start: number; end: number; chars: [string, number, number][] };
export const WORDS = vo.words as unknown as Word[];
export const LOUDNESS = vo.loudness as number[];
export const STAND_IN = vo.take.standIn as boolean;

export const ADDRESS: string = ADDRESS_TEXT;
export const BEAT: number = BEAT_FRAMES;
export const beat: (n: number) => number = beatAt;
export const CUT: { hook: number; generate: number; fix: number; convert: number; end: number; loop: number } = CUTS;

const made = makeCues(WORDS);
export const wordAt: (line: string, n: number) => number = made.wordAt;
export const wordEnd: (line: string, n: number) => number = made.wordEnd;
export const saidAt: (line: string, n: number, part: string) => number = made.saidAt;
export const CUE: {
  mascotIn: number; typeFrom: number; typeTo: number; tap: number; lands: number[]; dones: number[]; filesDone: number;
  slam: number; grab: number; drop: number; hit: number; diff: number; fixed: number;
  word: number; morph: number; converted: number; forge: number; url: number; urlDot: number; urlSaid: number[]; urlTyped: number[]; leave: number;
} = made.cue;

/** How loud the voice is at a frame, 0..1. */
export function loudness(f: number): number {
  const x = (f / FPS) * 60;
  const i = Math.floor(x);
  if (i < 0 || i >= LOUDNESS.length - 1) return 0;
  return LOUDNESS[i] + (LOUDNESS[i + 1] - LOUDNESS[i]) * (x - i);
}
