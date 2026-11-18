/**
 * Word timestamps for an audio file from the voice service's speech-to-text.
 * Returns the words only (no spacing or audio events): [{text, start, end}].
 */
import fs from 'node:fs';
import { readKey } from './key.mjs';

export async function transcribe(fileOrBuffer, { type = 'audio/mpeg', name = 'audio.mp3' } = {}) {
  const bytes = Buffer.isBuffer(fileOrBuffer) ? fileOrBuffer : fs.readFileSync(fileOrBuffer);
  const form = new FormData();
  form.append('model_id', 'scribe_v1');
  form.append('timestamps_granularity', 'word');
  form.append('language_code', 'en');
  form.append('file', new Blob([bytes], { type }), name);
  const res = await fetch('https://api.elevenlabs.io/v1/speech-to-text', { method: 'POST', headers: { 'xi-api-key': readKey() }, body: form });
  if (!res.ok) throw new Error(`transcription failed: HTTP ${res.status} ${(await res.text()).slice(0, 300)}`);
  return (await res.json()).words.filter(w => w.type === 'word').map(w => ({ text: w.text, start: w.start, end: w.end }));
}

/** Lower-case letters and digits only, the form words are compared in. */
export const norm = s => s.toLowerCase().replace(/[^a-z0-9']/g, '');
/** A heard word in the script's spelling: "RP" is "R P", "5M" is "Five M". */
export function spelled(n) {
  if (n === 'rp') return ['r', 'p'];
  if (n === 'rpforge') return ['r', 'p', 'forge'];
  if (/^(5m|fivem)$/.test(n)) return ['five', 'm'];
  if (n === '5') return ['five'];
  return [n];
}
