/**
 * The seven review stills: one frame per scene where its idea is on screen,
 * and the end card's last frame. Each is taken while its caption group is
 * fully on screen (a group comes in on its first word and goes just before
 * the next group's).
 */
import { cut, we, ws } from './words.mjs';

export const STILLS = () => [
  ['1-hook', ws(5) + 0.1],                  // "a sinking": the sub tilting, the red light, bubbles, the question
  ['2-chamber', ws(26) + 0.16],             // "air supply": the hose in the valve, its light just green
  ['3-inflate', (ws(33) + we(33)) / 2],     // "like a balloon": the suit and hood filling, the chip near 100%
  ['4-flood', we(45) + 0.04],               // "the sea outside": water over his head, both chips green
  ['5-ascent', ws(52) + 0.16],              // "rockets": open water, bubbles streaming past
  ['6-brand', ws(63) + 0.18],               // "A FIVEM SCRIPT": the prompt typing on the card
  ['7-end', cut.duration - 1 / 30],         // the last frame: Script ready, rpforge.co
];
