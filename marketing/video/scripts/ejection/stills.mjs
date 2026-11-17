/**
 * The six review stills: one frame per scene where its idea is on screen,
 * the last one the end card's final frame. Each is taken while its caption
 * group is fully on screen (a group comes in on its first word and goes just
 * before the next group's).
 */
import { cut, we, ws } from './words.mjs';

export const STILLS = () => [
  ['1-hook', ws(7) + 0.12],                 // "a falling jet?": the jet nose-down, smoke, the red light, the question
  ['2-handle', (ws(13) + ws(14)) / 2],      // "pulls a handle": the gloves pulling the striped handle up
  ['3-canopy', ws(19) + 0.3],               // "blows off": the canopy tumbling away, the flash's smoke
  ['4-arc', we(33) + 0.06],                 // "of the tail": the green arc over the tail, the gap marked, the check
  ['5-parachute', ws(48) + 0.18],           // "parachute opens": the main canopy open over the pilot
  ['6-end', cut.duration - 1 / 30],         // the last frame: Script ready, rpforge.co
];
