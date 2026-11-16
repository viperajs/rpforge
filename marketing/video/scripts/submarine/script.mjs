/**
 * The submarine short's words, voice and files. SCRIPT is what the video says
 * (and what the captions show); SPOKEN is the text sent to the voice, which
 * only spells the two names the way they are pronounced.
 *
 * Word indices (SCRIPT's words; src/submarine/timing.ts uses the same):
 *   0 How 1 do 2 sailors 3 escape 4 a 5 sinking 6 submarine?
 *   7 One 8 at 9 a 10 time, 11 they 12 climb 13 into 14 a 15 small 16 escape 17 chamber 18 and 19 plug
 *   20 their 21 suit 22 into 23 the 24 ship's 25 air 26 supply.
 *   27 The 28 suit 29 fills 30 up 31 like 32 a 33 balloon.
 *   34 Then 35 the 36 chamber 37 floods, 38 until 39 the 40 pressure 41 inside 42 equals 43 the 44 sea 45 outside.
 *   46 The 47 hatch 48 opens, 49 and 50 the 51 sailor 52 rockets 53 to 54 the 55 surface...
 *   56 straight 57 to 58 RPForge, 59 where 60 you 61 describe 62 a 63 FiveM 64 script 65 and 66 it 67 gets 68 built.
 */
import path from 'node:path';
import { HERE } from '../lib/key.mjs';

export const SCRIPT =
  'How do sailors escape a sinking submarine? ' +
  "One at a time, they climb into a small escape chamber and plug their suit into the ship's air supply. " +
  'The suit fills up like a balloon. ' +
  'Then the chamber floods, until the pressure inside equals the sea outside. ' +
  'The hatch opens, and the sailor rockets to the surface... ' +
  'straight to RPForge, where you describe a FiveM script and it gets built.';
export const SPOKEN = SCRIPT.replace('RPForge', 'R P Forge').replace('FiveM', 'Five M');

export const VOICE = '9hb1f7xQcMLB90qbYSY3'; // "Noah – Confident Canadian Narrator"
// A calm narrator at the voice's top speed: the script is long for 16.5 s.
export const VOICE_SETTINGS = { stability: 0.6, similarity_boost: 0.8, style: 0.1, speed: 1.2 };

export const FILES = {
  take: path.join(HERE, 'public', 'submarine', 'vo', 'submarine-vo.DRAFT.mp3'),
  timing: path.join(HERE, 'public', 'submarine', 'vo', 'submarine-vo.DRAFT.json'),
  cutWav: path.join(HERE, 'public', 'submarine', 'vo', 'submarine-vo.cut.DRAFT.wav'),
  cut: path.join(HERE, 'src', 'submarine', 'cut.json'),
  sfx: path.join(HERE, 'public', 'submarine', 'sfx'),
  out: path.join(HERE, 'out'),
};

/** Spoken-word spans of the sentences (indices into SPOKEN's words, where
 *  "R P Forge" and "Five M" are separate words), and where each scene should
 *  start by the brief: 0 / 2.5 / 6 / 8.5 / 12 / 16.5 s. The scene cuts are the
 *  first words of these sentences. */
export const SENTENCES = [
  { from: 0, to: 6, target: 0.15, say: 'How do sailors escape a sinking submarine?' },
  { from: 7, to: 26, target: 2.5, say: "One at a time, they climb into a small escape chamber and plug their suit into the ship's air supply." },
  { from: 27, to: 33, target: 6.0, say: 'The suit fills up like a balloon.' },
  { from: 34, to: 45, target: 8.5, say: 'Then the chamber floods, until the pressure inside equals the sea outside.' },
  { from: 46, to: 55, target: 12.0, say: 'The hatch opens, and the sailor rockets to the surface...' },
  { from: 56, to: 71, target: 16.5, say: 'straight to RPForge, where you describe a FiveM script and it gets built.' },
];
export const SPOKEN_WORDS = 72;
export const PIVOT = 16.5;
export const LAST_WORD_BY = 19.93;
export const DURATION = 20;
