#!/usr/bin/env node
/**
 * Cuts one recorded voice take to a scene's timeline.
 *
 *   node voice.js scenes/whatsnew
 *
 * The folder holds take.mp3 (the recording), take.json (per-character times
 * from the text-to-speech API: {text, start[], end[]}) and cut.json:
 *   { duration, tempo, segments: [{ from, to, at }] }
 * Each segment is seconds [from, to) of the take, placed at second `at` of the
 * video and played `tempo` times faster (pitch kept). Sentences are moved
 * whole, at the silences between them, so no cut lands inside a word.
 *
 * Writes vo.wav (the voice track, as long as the video) and vo.js, which sets
 * window.VO = { words: [{w, a, b}], chars: [[c, a, b]], env: [...], envRate }
 * for the scene: word times for captions, character times for mouth shapes
 * and the loudness envelope for how far the mouth opens.
 */
const { spawnSync } = require('child_process');
const fs = require('fs');
const path = require('path');

const SR = 44100, ENV_RATE = 120, PAD_IN = 0.04, PAD_OUT = 0.12, FADE = 0.02;
const local = path.join(__dirname, 'bin', 'ffmpeg');
const FF = fs.existsSync(local) ? local : 'ffmpeg';

const dir = process.argv[2];
if (!dir) { console.error('usage: voice.js <folder with take.mp3, take.json, cut.json>'); process.exit(1); }
const cut = JSON.parse(fs.readFileSync(path.join(dir, 'cut.json'), 'utf8'));
const take = JSON.parse(fs.readFileSync(path.join(dir, 'take.json'), 'utf8'));
const tempo = cut.tempo || 1;

// One segment of the take as mono float samples, already at the new tempo.
function segment(s) {
  const a = Math.max(0, s.from - PAD_IN), d = s.to + PAD_OUT - a;
  const r = spawnSync(FF, ['-v', 'error', '-ss', String(a), '-t', String(d), '-i', path.join(dir, 'take.mp3'),
    '-af', `atempo=${tempo}`, '-ac', '1', '-ar', String(SR), '-f', 'f32le', '-'],
    { maxBuffer: 1 << 28 });
  if (r.status !== 0) throw new Error(String(r.stderr));
  return new Float32Array(r.stdout.buffer, r.stdout.byteOffset, r.stdout.length >> 2);
}

const n = Math.round(cut.duration * SR);
const out = new Float32Array(n);
for (const s of cut.segments) {
  const pcm = segment(s), s0 = Math.round((s.at - PAD_IN / tempo) * SR), f = Math.round(FADE * SR);
  for (let i = 0; i < pcm.length && s0 + i < n; i++) {
    if (s0 + i < 0) continue;
    const g = Math.min(1, i / f, (pcm.length - 1 - i) / f);
    out[s0 + i] += pcm[i] * g;
  }
}
// Normalise to a fixed peak so the mix does not depend on the take's level.
let peak = 0; for (const v of out) peak = Math.max(peak, Math.abs(v));
const gain = peak ? 0.89 / peak : 1;

const wav = Buffer.alloc(44 + n * 2);
wav.write('RIFF', 0); wav.writeUInt32LE(36 + n * 2, 4); wav.write('WAVEfmt ', 8);
wav.writeUInt32LE(16, 16); wav.writeUInt16LE(1, 20); wav.writeUInt16LE(1, 22);
wav.writeUInt32LE(SR, 24); wav.writeUInt32LE(SR * 2, 28); wav.writeUInt16LE(2, 32); wav.writeUInt16LE(16, 34);
wav.write('data', 36); wav.writeUInt32LE(n * 2, 40);
for (let i = 0; i < n; i++) wav.writeInt16LE(Math.round(Math.max(-1, Math.min(1, out[i] * gain)) * 32767), 44 + i * 2);
fs.writeFileSync(path.join(dir, 'vo.wav'), wav);

// Loudness envelope, 0..1, one value per 1/ENV_RATE s.
const win = Math.round(SR / ENV_RATE), env = [];
for (let i = 0; i < n; i += win) {
  let s = 0; for (let j = i; j < i + win && j < n; j++) s += out[j] * out[j];
  env.push(Math.sqrt(s / win) * gain);
}
const top = Math.max(...env) || 1;
const envOut = env.map(v => Math.round(Math.min(1, v / top * 1.6) * 100) / 100);

// Character and word times on the video's clock.
const chars = [], words = [];
const r2 = x => Math.round(x * 1000) / 1000;
// Each character belongs to the one segment nearest its start time (inside it,
// or the API's times running a little wide of the audible speech the cut
// follows) — never to two: a short gap had put the f of "fifty" in both.
const gapTo = (s, a) => (a < s.from ? s.from - a : a >= s.to ? a - s.to : 0);
const owner = take.start.map(a => {
  let best = -1, d = Infinity;
  cut.segments.forEach((s, k) => { const g = gapTo(s, a);
    if (g < d && (a >= s.from - 0.15 && a < s.to + 0.3)) { best = k; d = g; } });
  return best;
});
for (const [k, s] of cut.segments.entries()) {
  const map = t => s.at + (t - s.from) / tempo;
  let word = null;
  for (let i = 0; i < take.text.length; i++) {
    const c = take.text[i], a = take.start[i], b = take.end[i];
    if (owner[i] !== k) continue;
    const ta = r2(map(Math.min(a, s.to))), tb = r2(map(Math.min(b, s.to)));
    if (/\s/.test(c)) { word = null; continue; }
    chars.push([c, ta, tb]);
    if (!word) { word = { w: '', a: ta, b: tb }; words.push(word); }
    word.w += c; word.b = tb;
  }
}
fs.writeFileSync(path.join(dir, 'vo.js'),
  '// Written by ../../voice.js from take.json and cut.json — do not edit.\n' +
  'window.VO = ' + JSON.stringify({ envRate: ENV_RATE, words, chars, env: envOut }) + ';\n');
console.log(words.map(w => `${w.a.toFixed(2)} ${w.w}`).join('\n'));
console.log(`vo.wav ${cut.duration}s, ${words.length} words, last word ends ${words[words.length - 1].b}s`);
