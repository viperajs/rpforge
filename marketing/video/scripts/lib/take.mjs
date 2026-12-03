// What a take is made from, and the name it is cached under. Shared by vo.mjs
// (which asks the API for one) and vo-import.mjs (which files one made in the
// ElevenLabs app), so both arrive at the same cache entry.
import { createHash } from 'node:crypto';
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { paths } from './env.mjs';

export function readScript() {
  const script = JSON.parse(readFileSync(paths.script, 'utf8'));
  // The text the voice reads, and where each caption word sits in it.
  const words = [];
  let spoken = '';
  for (const line of script.lines) {
    for (const w of line.words) {
      const [shown, said] = Array.isArray(w) ? w : [w, w];
      if (spoken) spoken += ' ';
      words.push({ line: line.id, text: shown, said, from: spoken.length, to: spoken.length + said.length });
      spoken += said;
    }
  }
  const request = {
    text: spoken,
    model_id: script.model,
    ...(script.settings ? { voice_settings: script.settings } : {}),
  };
  return { script, words, spoken, request };
}

export const hashOf = (script, request, voice) => createHash('sha256')
  .update(JSON.stringify({ voice: voice.id, format: script.outputFormat, request }))
  .digest('hex')
  .slice(0, 16);

export function cacheFiles(script, request, voice) {
  const hash = hashOf(script, request, voice);
  return { hash, mp3: join(paths.voCache, `${hash}.mp3`), meta: join(paths.voCache, `${hash}.json`) };
}

export function cached(script, request, voice) {
  const files = cacheFiles(script, request, voice);
  return existsSync(files.mp3) && existsSync(files.meta) ? files : null;
}

/** Where a recording is silent: [from, to] in seconds, runs of at least
 * `min` seconds more than `depth` dB under its loudest 10 ms. */
export function silences(samples, rate, { depth = 38, min = 0.06 } = {}) {
  const win = Math.round(rate / 100);
  const env = [];
  for (let i = 0; i + win <= samples.length; i += win) {
    let sum = 0;
    for (let n = i; n < i + win; n++) sum += samples[n] * samples[n];
    env.push(10 * Math.log10(sum / win + 1e-12));
  }
  const floor = Math.max(...env) - depth;
  const out = [];
  let run = null;
  env.forEach((v, i) => {
    if (v < floor) { if (run === null) run = i; return; }
    if (run !== null && (i - run) / 100 >= min) out.push([run / 100, i / 100]);
    run = null;
  });
  if (run !== null) out.push([run / 100, env.length / 100]);
  return out;
}
