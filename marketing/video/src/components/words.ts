import { wordTimes } from '../timeline.mjs';

type W = { word: string; from: number; to: number };

/** Start time (seconds into the line) of the first word matching `re`. */
export function wordStart(text: string, seconds: number, re: RegExp, nth = 0): number {
  const words: W[] = wordTimes(text, seconds);
  let seen = 0;
  for (const w of words) {
    if (re.test(w.word)) { if (seen === nth) return w.from; seen++; }
  }
  return 0;
}

export function wordEnd(text: string, seconds: number, re: RegExp, nth = 0): number {
  const words: W[] = wordTimes(text, seconds);
  let seen = 0;
  for (const w of words) {
    if (re.test(w.word)) { if (seen === nth) return w.to; seen++; }
  }
  return seconds;
}
