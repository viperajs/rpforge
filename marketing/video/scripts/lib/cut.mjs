/**
 * Cuts a take to a short's timeline from its cut list and levels it.
 * Each segment is decoded and time-stretched (pitch kept) with the ffmpeg
 * Remotion ships, placed at its `at` with 15 ms fades (the edges already sit
 * in pauses), then the speech is brought to about -12 dBFS RMS (≈ -14 LUFS,
 * where Reels, TikTok and Shorts play) under a look-ahead limiter at -1.5 dBFS.
 * Writes mono 16-bit 44.1 kHz, as long as the video.
 */
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import { HERE } from './key.mjs';

const SR = 44100, FADE = 0.015;

function ffmpeg(args) {
  const r = spawnSync('npx', ['remotion', 'ffmpeg', ...args], { cwd: HERE, maxBuffer: 1 << 28 });
  if (r.status !== 0) throw new Error(String(r.stderr));
  return r.stdout;
}
function wavSamples(b) {
  let o = 12;
  while (o + 8 <= b.length && b.toString('ascii', o, o + 4) !== 'data') o += 8 + b.readUInt32LE(o + 4);
  const start = o + 8, end = Math.min(b.length, start + (b.readUInt32LE(o + 4) || b.length));
  const out = new Float32Array((end - start) >> 1);
  for (let i = 0; i < out.length; i++) out[i] = b.readInt16LE(start + i * 2) / 32768;
  return out;
}
export function writeWav(file, samples, sr = SR) {
  const n = samples.length, wav = Buffer.alloc(44 + n * 2);
  wav.write('RIFF', 0); wav.writeUInt32LE(36 + n * 2, 4); wav.write('WAVEfmt ', 8);
  wav.writeUInt32LE(16, 16); wav.writeUInt16LE(1, 20); wav.writeUInt16LE(1, 22);
  wav.writeUInt32LE(sr, 24); wav.writeUInt32LE(sr * 2, 28); wav.writeUInt16LE(2, 32); wav.writeUInt16LE(16, 34);
  wav.write('data', 36); wav.writeUInt32LE(n * 2, 40);
  for (let i = 0; i < n; i++) wav.writeInt16LE(Math.round(Math.max(-1, Math.min(1, samples[i])) * 32767), 44 + i * 2);
  fs.writeFileSync(file, wav);
}

export function cutTake({ src, cut, out }) {
  const n = Math.round(cut.duration * SR), mix = new Float32Array(n);
  for (const s of cut.segments) {
    const raw = ffmpeg(['-v', 'error', '-ss', String(s.from), '-t', String(s.to - s.from), '-i', src,
      '-af', `atempo=${s.rate}`, '-ac', '1', '-ar', String(SR), '-c:a', 'pcm_s16le', '-f', 'wav', '-']);
    const pcm = wavSamples(raw), s0 = Math.round(s.at * SR), f = Math.round(FADE * SR);
    for (let i = 0; i < pcm.length && s0 + i < n; i++) {
      if (s0 + i < 0) continue;
      mix[s0 + i] += pcm[i] * Math.min(1, i / f, (pcm.length - 1 - i) / f);
    }
  }
  const W = Math.round(0.05 * SR), rms = [];
  for (let i = 0; i + W <= n; i += W) { let s = 0; for (let j = i; j < i + W; j++) s += mix[j] * mix[j]; rms.push(Math.sqrt(s / W)); }
  const loudest = Math.max(...rms), active = rms.filter(v => v > loudest * 0.1);
  const speech = Math.sqrt(active.reduce((a, v) => a + v * v, 0) / active.length);
  const G = Math.pow(10, -12 / 20) / speech, CEIL = Math.pow(10, -1.5 / 20);
  const LOOK = Math.round(0.004 * SR), REL = 1 - Math.exp(-1 / (0.08 * SR));
  const need = Float32Array.from(mix, v => Math.min(1, CEIL / Math.max(1e-9, Math.abs(v * G))));
  let g = 1;
  for (let i = 0; i < n; i++) {
    let m = 1; for (let j = i; j < Math.min(n, i + LOOK); j++) if (need[j] < m) m = need[j];
    g = m < g ? m : g + (Math.min(1, m) - g) * REL;
    mix[i] *= G * g;
  }
  writeWav(out, mix);
}
