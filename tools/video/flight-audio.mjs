// Synthesises the flight film's soundtrack on its own (render-flight.sh renders
// the picture in parallel halves, so frames.js never sees the whole timeline).
//   node flight-audio.mjs <out.wav>
import { createRequire } from 'module';
import fs from 'fs';
import { soundCues } from './scenes/flight/shots.js';
import { DURATION } from './scenes/flight/shots.js';

const require = createRequire(import.meta.url);
const { synth } = require('./sfx.js');
const out = process.argv[2];
if (!out) { console.error('usage: node flight-audio.mjs <out.wav>'); process.exit(1); }
fs.writeFileSync(out, synth(soundCues(), DURATION));
console.log(`звук: ${out} (${DURATION}s)`);
