#!/usr/bin/env node
/**
 * The submarine short's audio: cuts the take to the timeline (src/submarine/cut.json →
 * FILES.cutWav, ../lib/cut.mjs) and synthesises the sound effects (./sfx.mjs).
 *
 *   node scripts/submarine/audio.mjs
 */
import fs from 'node:fs';
import path from 'node:path';
import { cutTake } from '../lib/cut.mjs';
import { FILES } from './script.mjs';

const cut = JSON.parse(fs.readFileSync(FILES.cut, 'utf8'));
if (cut.provisional) { console.error('src/submarine/cut.json is still the estimate: record the take, align it and run sub:place first.'); process.exit(1); }
cutTake({ src: FILES.take, cut, out: FILES.cutWav });
console.log(`${path.relative(process.cwd(), FILES.cutWav)}: ${cut.duration} s, ${cut.segments.length} segments`);
await import('./sfx.mjs');
