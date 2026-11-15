/** The review stills: one frame per scene where its idea is on screen, and the last frame. */
import { cut, we, ws } from './words.mjs';

// Each still is taken while its caption group is fully on screen (a group fades
// in on its first word and out just before the next group's).
export const STILLS = [
  ['1-forge', ws(9) - 0.04],     // just before the cut on "heated": the bar orange, the chip at 1200 °C, "is heated"
  ['2-anvil', ws(20) + 0.06],    // a strike on "hammered" (again), sparks
  ['3-diagram', ws(25) + 0.12],  // "weak": the arrows pushing the spots out
  ['4-quench', ws(34) + 0.1],    // "into oil": the blade under, the steam burst
  ['5-brand', ws(48) + 0.2],     // "FiveM": the prompt typing, "A FIVEM SCRIPT" fully on screen
  ['6-end', cut.duration - 1 / 30], // the last frame
];
