#!/usr/bin/env node
/**
 * The ejection short's audio: cuts the take to the timeline (src/ejection/cut.json →
 * FILES.cutWav, ../lib/cut.mjs), lifts it by GAIN_DB under the same −1.5 dBFS
 * limiter, and synthesises the sound effects (./sfx.mjs).
 *
 *   node scripts/ejection/audio.mjs
 *
 * GAIN_DB: ../lib/cut.mjs levels speech to about −12 dBFS RMS, which put the
 * submarine short at −15.5 LUFS. This take pauses longer between sentences (the
 * brief's cut times leave room), so the same level measured −16.6 LUFS; 2 dB
 * more brings it back to about −14.5 with the peaks still under −1 dBTP.
 */
import fs from 'node:fs';
import path from 'node:path';
import { cutTake, writeWav } from '../lib/cut.mjs';
import { FILES } from './script.mjs';

const GAIN_DB = 2, CEIL = Math.pow(10, -1.5 / 20), SR = 44100;

const cut = JSON.parse(fs.readFileSync(FILES.cut, 'utf8'));
if (cut.provisional) { console.error('src/ejection/cut.json is still the estimate: record the take, align it and run ej:place first.'); process.exit(1); }
cutTake({ src: FILES.take, cut, out: FILES.cutWav });

// the lift: gain, then a look-ahead limiter like ../lib/cut.mjs's
const b = fs.readFileSync(FILES.cutWav);
let o = 12; while (b.toString('ascii', o, o + 4) !== 'data') o += 8 + b.readUInt32LE(o + 4);
const n = b.readUInt32LE(o + 4) >> 1, x = new Float32Array(n), G = Math.pow(10, GAIN_DB / 20);
for (let i = 0; i < n; i++) x[i] = (b.readInt16LE(o + 8 + i * 2) / 32768) * G;
const LOOK = Math.round(0.004 * SR), REL = 1 - Math.exp(-1 / (0.08 * SR));
const need = Float32Array.from(x, v => Math.min(1, CEIL / Math.max(1e-9, Math.abs(v))));
let g = 1;
for (let i = 0; i < n; i++) {
  let m = 1; for (let j = i; j < Math.min(n, i + LOOK); j++) if (need[j] < m) m = need[j];
  g = m < g ? m : g + (Math.min(1, m) - g) * REL;
  x[i] *= g;
}
writeWav(FILES.cutWav, x);
console.log(`${path.relative(process.cwd(), FILES.cutWav)}: ${cut.duration} s, ${cut.segments.length} segments, +${GAIN_DB} dB`);
await import('./sfx.mjs');
