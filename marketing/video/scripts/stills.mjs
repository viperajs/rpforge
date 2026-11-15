/** The review stills: one frame per scene where its idea is on screen, and the last frame. */
import { cut, we, ws } from './words.mjs';

export const STILLS = [
  ['1-forge', ws(9) - 0.32],     // just before the cut on "heated": the bar orange, the chip at 1200 °C
  ['2-anvil', ws(20) + 0.06],    // a strike on "hammered" (again), sparks
  ['3-diagram', ws(26) + 0.2],   // "weak spots": the arrows pushing them out
  ['4-quench', ws(32) + 0.42],   // "plunged into oil": the steam burst
  ['5-brand', we(49) - 0.1],     // "a FiveM script": the prompt typing
  ['6-end', cut.duration - 1 / 30], // the last frame
];
