#!/usr/bin/env node
/**
 * Places the submarine take on the 20 s timeline: writes src/submarine/cut.json
 * from the take's timings (FILES.timing) and loudness, by ../lib/place.mjs.
 *
 *   node scripts/submarine/place.mjs
 *
 * The scene cuts are the sentences' first words, each as near the brief's
 * time as the take allows (0 / 2.5 / 6 / 8.5 / 12 s); "straight" lands on
 * 16.5 s with no pause before it, and the last word ends by 19.93 s.
 */
import fs from 'node:fs';
import { envelope } from '../envelope.mjs';
import { placeTake } from '../lib/place.mjs';
import { spokenWords } from '../lib/words.mjs';
import { DURATION, FILES, LAST_WORD_BY, PIVOT, SENTENCES, SPOKEN_WORDS } from './script.mjs';

const take = JSON.parse(fs.readFileSync(FILES.timing, 'utf8'));
const words = spokenWords(take);
if (words.length !== SPOKEN_WORDS) throw new Error(`expected ${SPOKEN_WORDS} spoken words, found ${words.length}`);
const db = fs.existsSync(FILES.take) && !take.provisional ? envelope(FILES.take) : null;
const placed = placeTake({ words, db, sentences: SENTENCES, pivot: PIVOT, lastBy: LAST_WORD_BY });
fs.writeFileSync(FILES.cut, JSON.stringify({
  note: 'Written by scripts/submarine/place.mjs from the take: seconds [from, to) of the take play at second `at`, `rate` times faster (pitch kept). '
    + 'The scene cuts are the sentences\' first words, as near 0 / 2.5 / 6 / 8.5 / 12 s as the take allows; "straight" lands on 16.5 s with no pause '
    + 'before it and the last word ends by 19.93 s. scripts/submarine/audio.mjs cuts the audio from this and src/submarine/timing.ts maps every word through it.',
  provisional: take.provisional || undefined,
  duration: DURATION,
  segments: placed.segments,
}, null, 1) + '\n');
for (const s of placed.segments) console.log(`${s.at.toFixed(2)}–${(s.at + (s.to - s.from) / s.rate).toFixed(2)}  ×${s.rate}  ${s.say}`);
console.log(`before the pivot ×${placed.preRate.toFixed(3)}, pivot sentence ×${placed.pivotRate.toFixed(3)}, last word ends ${placed.lastEnd.toFixed(2)} s`);
