/**
 * Derived timings that both a scene and the sound track need: when each key
 * of the prompt is struck, when each line of the file appears, when each
 * pip and token lands. Pure — no Remotion imports.
 */
import {T} from './beats';
import {COPY} from './config';
import {hash} from './lib/hash';

// Typing rhythm: uneven like a person, but fixed — the same every render.
export const KEY_TIMES = (() => {
  const text = COPY.ui.prompt;
  const weights = Array.from(text, (ch, i) => (ch === ' ' ? 1.5 : 0.6 + hash(i + 7) * 0.9));
  const total = weights.reduce((a, b) => a + b, 0);
  let acc = 0;
  return weights.map((w) => {
    acc += w;
    return T.typeStart + ((acc - w) / total) * (T.typeEnd - T.typeStart);
  });
})();

// The send button lights up once three characters are in (the app's rule).
export const BUTTON_LIT = KEY_TIMES[2];

// The generated file streams line by line.
export const LINE_DUR = 4.5;
export const LINE_START = COPY.ui.code.map(
  (_, i) => T.genStart + 6 + ((T.genEnd - 6 - (T.genStart + 6)) * i) / (COPY.ui.code.length - 1),
);

// Price list rows and their pips.
export const rowAt = (i: number) => T.rowsStart + i * T.rowStagger;
export const pipAt = (row: number, k: number) => rowAt(row) + 5 + k * 1.6;
export const freeAt = (row: number) => rowAt(row) + 7;

// End card: the 50 credits fill in diagonal waves.
export const PACK_GRID = {cols: 10, rows: 5};
export const tokenAt = (k: number) =>
  T.tokensIn + (Math.floor(k / PACK_GRID.cols) + (k % PACK_GRID.cols)) * 0.9;
