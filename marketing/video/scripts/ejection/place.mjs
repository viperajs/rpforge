#!/usr/bin/env node
/**
 * Places the ejection take on the 20 s timeline: writes src/ejection/cut.json
 * from the take's timings (FILES.timing) and loudness, by ../lib/place.mjs.
 *
 *   node scripts/ejection/place.mjs
 *
 * The scene cuts are the sentences' first words, each as near the brief's
 * time as the take allows (0 / 2.5 / 5 / 7.5 / 11 s); "straight" lands on
 * 16.5 s with no pause before it, and the last word ends by 19.93 s. The
 * sentence before the pivot keeps its 11 s start by breathing at its commas
 * (../lib/breathe.mjs): one beat each for the small chute, the seat dropping
 * away and the main parachute.
 */
import fs from 'node:fs';
import { envelope } from '../envelope.mjs';
import { breathe } from '../lib/breathe.mjs';
import { placeTake } from '../lib/place.mjs';
import { spokenWords } from '../lib/words.mjs';
import { DURATION, FILES, LAST_WORD_BY, PIVOT, SENTENCES, SPOKEN_WORDS } from './script.mjs';

const take = JSON.parse(fs.readFileSync(FILES.timing, 'utf8'));
const words = spokenWords(take);
if (words.length !== SPOKEN_WORDS) throw new Error(`expected ${SPOKEN_WORDS} spoken words, found ${words.length}`);
const db = fs.existsSync(FILES.take) && !take.provisional ? envelope(FILES.take) : null;
const placed = placeTake({ words, db, sentences: SENTENCES, pivot: PIVOT, lastBy: LAST_WORD_BY });
const last = SENTENCES.length - 2;
const breathed = breathe({ segments: placed.segments, index: last, words, db, sentence: SENTENCES[last] });
placed.segments = breathed.segments;
fs.writeFileSync(FILES.cut, JSON.stringify({
  note: 'Written by scripts/ejection/place.mjs from the take: seconds [from, to) of the take play at second `at`, `rate` times faster (pitch kept). '
    + 'The scene cuts are the sentences\' first words, as near 0 / 2.5 / 5 / 7.5 / 11 s as the take allows; "straight" lands on 16.5 s with no pause '
    + 'before it and the last word ends by 19.93 s; the sentence before the pivot breathes at its commas to keep its own start. scripts/ejection/audio.mjs cuts the audio from this and src/ejection/timing.ts maps every word through it.',
  provisional: take.provisional || undefined,
  duration: DURATION,
  segments: placed.segments,
}, null, 1) + '\n');
for (const s of placed.segments) console.log(`${s.at.toFixed(2)}–${(s.at + (s.to - s.from) / s.rate).toFixed(2)}  ×${s.rate}  ${s.say}`);
console.log(`before the pivot ×${placed.preRate.toFixed(3)}, pivot sentence ×${placed.pivotRate.toFixed(3)}, last word ends ${placed.lastEnd.toFixed(2)} s`);
if (breathed.moved) console.log(`sentence ${last + 1} starts ${breathed.moved.toFixed(2)} s earlier, its commas held ${breathed.pauses.map(p => p.toFixed(2)).join(' / ')} s`);
