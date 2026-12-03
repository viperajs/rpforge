// Where things are on the 1080 × 1920 frame, shared by the scenes and by the
// mascot's choreography so a hand lands on the control it means to touch.
import { CARD_X, CARD_Y, K } from './theme';
import type { Vec } from './lib/math';

/** Site pixels inside a card at (CARD_X, CARD_Y) → video pixels. */
export const at = (nx: number, ny: number): Vec => [CARD_X + nx * K, CARD_Y + ny * K];

export const HOME: Vec = [300, 1530];

// Generate: the composer of the ScriptForge frame while the sentence is typed.
export const GEN = {
  composerY: 46 + 18 + 44,            // site px from the card's top
  cardTyping: 46 + 18 + 44 + 66 + 18, // the card's height while typing
  cardBuilt: 46 + 18 + 41 + 12 + 32 + 12 + 7 * 24.7 + 12,
  button: at(400 - 18 - 10 - 54, 46 + 18 + 44 + 66 - 10 - 18) as Vec,
  rowsY: 46 + 18 + 41 + 12 + 32 + 12, // first file row, site px
  rowPitch: 24.7,
} as const;

// Fix
export const FIX = {
  strip: [540, 1078] as Vec,          // the red console line, before it is pasted
  textarea: [540, 703] as Vec,        // the error box of the composer
  pill: [540, 730] as Vec,
  anvil: [730, 1404] as Vec,          // top centre of the anvil
  file: [730, 1294] as Vec,           // centre of the broken file standing on it
  check: [912, 548] as Vec,
} as const;

// Convert
export const CONV = {
  word: [540, 1042] as Vec,
  check: [948, 962] as Vec,
} as const;

// End card
export const END = {
  mark: [540, 452] as Vec,
  word: 694,
  url: 877,
  frameworks: 997,
  mascot: [540, 1536] as Vec,
} as const;
