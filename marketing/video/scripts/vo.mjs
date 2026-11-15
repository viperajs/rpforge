#!/usr/bin/env node
/**
 * Records the voiceover for the forge short in one take and saves it with its
 * per-character timings.
 *
 *   node scripts/vo.mjs [--stand-in]
 *
 * Writes public/vo/forge-vo.DRAFT.mp3 and public/vo/forge-vo.DRAFT.json
 * ({text, start[], end[]}: every character's start and end in seconds).
 * src/timing.ts reads the JSON, so every cut and caption follows the take.
 *
 * Then `node scripts/place-cut.mjs && npm run audio && npm run render`.
 *
 * DRAFT: the voice is "Noah – Confident Canadian Narrator", a library voice,
 * and a free plan cannot use library voices through the API (HTTP 402
 * paid_plan_required). On that refusal this script stops and leaves the
 * current take alone; record Noah elsewhere (the voice app or connector) and
 * time it with scripts/align.mjs, or pass --stand-in to record a built-in
 * narrator voice (DRAFT_VOICE) instead. Free-plan audio is not for commercial
 * use either way: record on a paid plan, re-render, and only then drop .DRAFT
 * from the file names and from VO_FILE / VO_TIMING in src/timing.ts.
 *
 * The key is read from .env.local (this folder, then the repository root):
 * ELEVENLABS_API_KEY=... It is never printed. Without one the request goes
 * out with a placeholder, for a network that adds the key itself.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { SPOKEN } from './script.mjs';

const HERE = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const VOICE = '9hb1f7xQcMLB90qbYSY3'; // "Noah – Confident Canadian Narrator"
// A built-in narrator voice every plan may use, for the draft only.
const DRAFT_VOICE = 'nPczCjzI2devNBz1zQrb';

function readKey() {
  for (const file of [path.join(HERE, '.env.local'), path.join(HERE, '..', '..', '.env.local')]) {
    if (!fs.existsSync(file)) continue;
    const m = fs.readFileSync(file, 'utf8').match(/^\s*ELEVENLABS_API_KEY\s*=\s*["']?([^"'\s]+)/m);
    if (m) return m[1];
  }
  return process.env.ELEVENLABS_API_KEY || 'placeholder';
}

async function record(voice) {
  return fetch(`https://api.elevenlabs.io/v1/text-to-speech/${voice}/with-timestamps?output_format=mp3_44100_128`, {
    method: 'POST',
    headers: { 'xi-api-key': readKey(), 'content-type': 'application/json' },
    body: JSON.stringify({
      text: SPOKEN,
      model_id: 'eleven_multilingual_v2',
      // A calm narrator: steady, little style, a touch faster than default so
      // the read fits 20 seconds.
      voice_settings: { stability: 0.6, similarity_boost: 0.8, style: 0.1, speed: 1.06 },
    }),
  });
}

let voice = VOICE, note = 'Recorded with Noah on a plan not yet confirmed as paid. Re-record on a paid plan before publishing.';
let res = await record(VOICE);
if (res.status === 402) {
  const why = await res.text();
  if (why.includes('paid_plan_required') && !process.argv.includes('--stand-in')) {
    console.error('Noah needs a paid plan through the API. The current take is left as it is.\n'
      + 'Record Noah in the voice app and run scripts/align.mjs on it, or pass --stand-in for a built-in voice.');
    process.exit(1);
  }
  if (!why.includes('paid_plan_required')) { console.error(`voice request failed: HTTP 402
${why.slice(0, 400)}`); process.exit(1); }
  console.warn('Noah needs a paid plan: recording the draft with the built-in narrator voice instead.');
  voice = DRAFT_VOICE;
  note = 'DRAFT: Noah needs a paid plan, so this take uses a built-in stand-in voice on a free plan (not for commercial use). Re-record with scripts/vo.mjs on a paid plan and re-render before publishing.';
  res = await record(DRAFT_VOICE);
}
if (!res.ok) {
  console.error(`voice request failed: HTTP ${res.status}`);
  console.error((await res.text()).slice(0, 400));
  process.exit(1);
}
const body = await res.json();
const a = body.alignment;
const out = path.join(HERE, 'public', 'vo');
fs.mkdirSync(out, { recursive: true });
fs.writeFileSync(path.join(out, 'forge-vo.DRAFT.mp3'), Buffer.from(body.audio_base64, 'base64'));
fs.writeFileSync(path.join(out, 'forge-vo.DRAFT.json'), JSON.stringify({
  draft: note,
  voice,
  wanted_voice: VOICE,
  spoken: SPOKEN,
  text: a.characters.join(''),
  start: a.character_start_times_seconds,
  end: a.character_end_times_seconds,
}));
console.log(`take: ${a.character_end_times_seconds.at(-1).toFixed(2)} s, ${a.characters.length} characters`);
