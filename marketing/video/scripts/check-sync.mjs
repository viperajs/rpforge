#!/usr/bin/env node
/**
 * Checks that the captions match the voice in a rendered video: transcribes the
 * video's own audio with word timestamps and compares each word's start with
 * the time the captions use for it (scripts/words.mjs = src/timing.ts).
 *
 *   node scripts/check-sync.mjs [out/forge-short-9x16.mp4]
 *
 * What the viewer sees is each caption group appearing on its first word, so
 * that word must be heard within 0.15 s of the group's appearance. Every other
 * word must be heard within 0.2 s of its time or inside its own spoken span:
 * the transcriber's word stamps jitter by about ±0.15 s in fast speech (two
 * transcriptions of the same audio put "describe" 0.17 s apart). Exits 1 on
 * either, or if fewer than 90% of the script's words were matched. Key
 * handling as in scripts/vo.mjs.
 */
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { HERE, WORDS } from './words.mjs';
import { CAPTION_FIRST_WORDS } from './captions.mjs';

const video = path.resolve(HERE, process.argv[2] || 'out/forge-short-9x16.mp4');
const r = spawnSync('npx', ['remotion', 'ffmpeg', '-v', 'error', '-i', video, '-vn', '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', '-f', 'wav', '-'],
  { cwd: HERE, maxBuffer: 1 << 28 });
if (r.status !== 0) { console.error(String(r.stderr)); process.exit(1); }

function readKey() {
  for (const f of [path.join(HERE, '.env.local'), path.join(HERE, '..', '..', '.env.local')]) {
    if (!fs.existsSync(f)) continue;
    const m = fs.readFileSync(f, 'utf8').match(/^\s*ELEVENLABS_API_KEY\s*=\s*["']?([^"'\s]+)/m);
    if (m) return m[1];
  }
  return process.env.ELEVENLABS_API_KEY || 'placeholder';
}
const form = new FormData();
form.append('model_id', 'scribe_v1');
form.append('timestamps_granularity', 'word');
form.append('language_code', 'en');
form.append('file', new Blob([r.stdout], { type: 'audio/wav' }), 'audio.wav');
const res = await fetch('https://api.elevenlabs.io/v1/speech-to-text', { method: 'POST', headers: { 'xi-api-key': readKey() }, body: form });
if (!res.ok) { console.error(`transcription failed: HTTP ${res.status} ${(await res.text()).slice(0, 300)}`); process.exit(1); }
const heard = (await res.json()).words.filter(w => w.type === 'word');
console.log(`transcript: ${heard.map(w => w.text).join(' ')}\n`);

// Match in order: each script word against the next heard words with the same letters.
const norm = s => s.toLowerCase().replace(/[^a-z0-9']/g, '');
let j = 0, matched = 0, worst = 0, bad = 0;
for (const w of WORDS) {
  const want = norm(w.text);
  let k = j;
  // the transcript may write the names apart or in figures: "RP Forge", "5M"
  const same = h => h === want || (want === 'rpforge' && /^(rp|r)$/.test(h)) || (want === 'fivem' && /^(5m|five)$/.test(h));
  while (k < heard.length && k < j + 4 && !same(norm(heard[k].text))) k++;
  if (k < heard.length && k < j + 4) {
    // A word is in sync when the transcript's start is within 0.15 s of the
    // caption's, or falls inside the spoken word (the transcriber stamps a
    // merged token such as "5M" somewhere inside it).
    const first = CAPTION_FIRST_WORDS.has(WORDS.indexOf(w)), d = heard[k].start - w.start;
    const off = first ? Math.abs(d) > 0.15 : Math.abs(d) > 0.2 && !(heard[k].start >= w.start && heard[k].start <= w.end);
    matched++; worst = Math.max(worst, Math.abs(d)); if (off) bad++;
    console.log(`${(first ? '* ' : '  ') + w.text.padEnd(12)} caption ${w.start.toFixed(2)}-${w.end.toFixed(2)}  heard ${heard[k].start.toFixed(2)}  ${d >= 0 ? '+' : ''}${d.toFixed(2)}${off ? '  <-- off' : ''}`);
    j = k + 1;
  } else console.log(`${w.text.padEnd(12)} caption ${w.start.toFixed(2)}  (not matched in the transcript)`);
}
console.log(`\n(* = a caption group's first word, when the group appears)\n${matched}/${WORDS.length} words matched, worst offset ${worst.toFixed(2)} s, ${bad} out of sync`);
process.exit(bad || matched < WORDS.length * 0.9 ? 1 : 0);
