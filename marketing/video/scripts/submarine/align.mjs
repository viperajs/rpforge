#!/usr/bin/env node
/**
 * Times a submarine take recorded anywhere (the voice app, its connector, a
 * studio) so the video can use it.
 *
 *   node scripts/submarine/align.mjs <take.mp3> [--note "..."]
 *
 * Copies the take to FILES.take and writes its per-character timings to
 * FILES.timing (../lib/align.mjs: the transcript's words matched to the
 * script's, edges moved to the sound across every real pause). Then
 * `npm run sub:place && npm run sub:audio && npm run sub:render`.
 */
import { alignTake } from '../lib/align.mjs';
import { FILES, SPOKEN, VOICE, VOICE_SETTINGS } from './script.mjs';

const args = process.argv.slice(2);
const i = args.indexOf('--note'), note = i >= 0 ? args.splice(i, 2)[1] : null;
if (!args[0]) { console.error('usage: align.mjs <take.mp3> [--note "..."]'); process.exit(1); }
const r = await alignTake({
  src: args[0], spoken: SPOKEN, outMp3: FILES.take, outJson: FILES.timing,
  meta: { draft: 'Re-render from a paid-plan take before publishing.', voice: VOICE, settings: VOICE_SETTINGS, ...(note ? { note } : {}) },
});
console.log(`take ${r.length.toFixed(2)} s: ${r.words} script words, ${r.heard} heard${r.missed.length ? `, not heard: ${r.missed.join(' ')}` : ''}`);
