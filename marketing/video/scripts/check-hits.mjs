#!/usr/bin/env node
/**
 * Checks that the hammer is heard on every strike: decodes a rendered video's
 * audio, takes the energy above ~2 kHz (where the hit's metal partials are and
 * the voice has little) in 10 ms steps, and looks for its jump within 60 ms of
 * each strike time (scripts/words.mjs = src/timing.ts).
 *
 *   node scripts/check-hits.mjs [out/forge-short-9x16.mp4]
 *
 * Prints each strike with where the transient was found and how far it rises
 * over the scene's median; exits 1 if a strike has none.
 */
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { BEAT, HERE, STRIKES } from './words.mjs';

const video = path.resolve(HERE, process.argv[2] || 'out/forge-short-9x16.mp4');
const SR = 48000;
const r = spawnSync('npx', ['remotion', 'ffmpeg', '-v', 'error', '-i', video, '-vn', '-ac', '1', '-ar', String(SR), '-c:a', 'pcm_s16le', '-f', 'wav', '-'],
  { cwd: HERE, maxBuffer: 1 << 28 });
if (r.status !== 0) { console.error(String(r.stderr)); process.exit(1); }
const b = r.stdout;
let o = 12; while (b.toString('ascii', o, o + 4) !== 'data') o += 8 + b.readUInt32LE(o + 4);
const x = new Float32Array((b.length - o - 8) >> 1);
for (let i = 0; i < x.length; i++) x[i] = b.readInt16LE(o + 8 + i * 2) / 32768;
// a crude high-pass (second difference), then RMS in 10 ms steps
const step = SR / 100, env = [];
for (let i = 2; i + step < x.length; i += step) {
  let s = 0; for (let j = i; j < i + step; j++) { const d = x[j] - 2 * x[j - 1] + x[j - 2]; s += d * d; }
  env.push(Math.sqrt(s / step));
}
const at = t => env[Math.max(0, Math.min(env.length - 1, Math.round(t * 100)))];
const scene = env.slice(Math.round((STRIKES[0] - 0.5) * 100), Math.round((STRIKES.at(-1) + 0.5) * 100)).sort((p, q) => p - q);
const median = scene[scene.length >> 1];
let missing = 0;
console.log(`beat ${BEAT.toFixed(3)} s, ${STRIKES.length} strikes\n`);
for (const s of STRIKES) {
  let best = -1, bt = s;
  for (let t = s - 0.02; t <= s + 0.06; t += 0.01) if (at(t) > best) { best = at(t); bt = t; }
  const rise = best / median, ok = rise > 3;
  if (!ok) missing++;
  console.log(`strike ${s.toFixed(2)} s  transient ${bt.toFixed(2)} s  ×${rise.toFixed(1)} over the scene's median${ok ? '' : '  <-- not heard'}`);
}
console.log(`\n${STRIKES.length - missing}/${STRIKES.length} strikes heard`);
process.exit(missing ? 1 : 0);
