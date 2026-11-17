/**
 * The ejection short's words, voice and files. SCRIPT is what the video says
 * (and what the captions show); SPOKEN is the text sent to the voice, which
 * only spells the two names the way they are pronounced.
 *
 * Word indices (SCRIPT's words; src/ejection/timing.ts uses the same):
 *   0 How 1 does 2 a 3 fighter 4 pilot 5 escape 6 a 7 falling 8 jet?
 *   9 The 10 pilot 11 pulls 12 a 13 handle 14 between 15 their 16 knees.
 *   17 The 18 canopy 19 blows 20 off.
 *   21 A 22 rocket 23 under 24 the 25 seat 26 fires, 27 throwing 28 the 29 pilot 30 clear 31 of 32 the 33 tail.
 *   34 A 35 small 36 chute 37 steadies 38 the 39 fall, 40 the 41 seat 42 drops 43 away, 44 and 45 the 46 main
 *   47 parachute 48 opens...
 *   49 straight 50 to 51 RPForge, 52 where 53 you 54 describe 55 a 56 FiveM 57 script 58 and 59 it 60 gets 61 built.
 */
import path from 'node:path';
import { HERE } from '../lib/key.mjs';

export const SCRIPT =
  'How does a fighter pilot escape a falling jet? ' +
  'The pilot pulls a handle between their knees. ' +
  'The canopy blows off. ' +
  'A rocket under the seat fires, throwing the pilot clear of the tail. ' +
  'A small chute steadies the fall, the seat drops away, and the main parachute opens... ' +
  'straight to RPForge, where you describe a FiveM script and it gets built.';
export const SPOKEN = SCRIPT.replace('RPForge', 'R P Forge').replace('FiveM', 'Five M');

export const VOICE = '9hb1f7xQcMLB90qbYSY3'; // "Noah – Confident Canadian Narrator"
// The same calm read as the other shorts, at the voice's top speed, so the pivot sentence fits its 3.4 s.
export const VOICE_SETTINGS = { stability: 0.6, similarity_boost: 0.8, style: 0.1, speed: 1.2 };

export const FILES = {
  take: path.join(HERE, 'public', 'ejection', 'vo', 'ejection-vo.DRAFT.mp3'),
  timing: path.join(HERE, 'public', 'ejection', 'vo', 'ejection-vo.DRAFT.json'),
  cutWav: path.join(HERE, 'public', 'ejection', 'vo', 'ejection-vo.cut.DRAFT.wav'),
  cut: path.join(HERE, 'src', 'ejection', 'cut.json'),
  sfx: path.join(HERE, 'public', 'ejection', 'sfx'),
  out: path.join(HERE, 'out'),
};

/** Spoken-word spans of the sentences (indices into SPOKEN's words, where
 *  "R P Forge" and "Five M" are separate words), and where each scene should
 *  start by the brief: 0 / 2.5 / 5 / 7.5 / 11 / 16.5 s. The scene cuts are the
 *  first words of these sentences. */
export const SENTENCES = [
  { from: 0, to: 8, target: 0.15, say: 'How does a fighter pilot escape a falling jet?' },
  { from: 9, to: 16, target: 2.5, say: 'The pilot pulls a handle between their knees.' },
  { from: 17, to: 20, target: 5.0, say: 'The canopy blows off.' },
  { from: 21, to: 33, target: 7.5, say: 'A rocket under the seat fires, throwing the pilot clear of the tail.' },
  { from: 34, to: 48, target: 11.0, say: 'A small chute steadies the fall, the seat drops away, and the main parachute opens...' },
  { from: 49, to: 64, target: 16.5, say: 'straight to RPForge, where you describe a FiveM script and it gets built.' },
];
export const SPOKEN_WORDS = 65;
export const PIVOT = 16.5;
export const LAST_WORD_BY = 19.93;
export const DURATION = 20;
