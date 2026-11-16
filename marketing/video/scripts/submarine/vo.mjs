#!/usr/bin/env node
/**
 * Records the submarine voiceover in one take through the voice API.
 *
 *   node scripts/submarine/vo.mjs
 *
 * Writes the take and its per-character timings (FILES.take, FILES.timing).
 * Then `npm run sub:place && npm run sub:audio && npm run sub:render`.
 *
 * DRAFT: Noah is a library voice, and a free plan cannot use library voices
 * through the API (HTTP 402 paid_plan_required). On that refusal this script
 * stops and leaves the current take alone: record Noah in the voice app (or
 * its connector) at speed 1.2 and time it with scripts/submarine/align.mjs.
 * Free-plan audio is not for commercial use either way: record on a paid plan,
 * re-render, and only then drop .DRAFT from the file names (src/submarine/timing.ts).
 */
import fs from 'node:fs';
import path from 'node:path';
import { speak } from '../lib/tts.mjs';
import { FILES, SPOKEN, VOICE, VOICE_SETTINGS } from './script.mjs';

const r = await speak(SPOKEN, VOICE, VOICE_SETTINGS);
if (r.status !== 200) {
  console.error(r.status === 402 && r.error.includes('paid_plan_required')
    ? 'Noah needs a paid plan through the API. The current take is left as it is.\nRecord it in the voice app at speed 1.2 and run scripts/submarine/align.mjs on it.'
    : `voice request failed: HTTP ${r.status}\n${r.error}`);
  process.exit(1);
}
const a = r.alignment;
fs.mkdirSync(path.dirname(FILES.take), { recursive: true });
fs.writeFileSync(FILES.take, r.audio);
fs.writeFileSync(FILES.timing, JSON.stringify({
  draft: 'Re-render from a paid-plan take before publishing.', voice: VOICE, settings: VOICE_SETTINGS,
  timing: 'the API\'s own character times', spoken: SPOKEN, text: a.characters.join(''),
  start: a.character_start_times_seconds, end: a.character_end_times_seconds,
}));
console.log(`take: ${a.character_end_times_seconds.at(-1).toFixed(2)} s`);
