#!/usr/bin/env node
/**
 * Checks a rendered "Why wait?" ad (default: all four videos in out/):
 *
 *   - the file: 20 s at 30 frames a second, 1080×1920 or 1920×1080, with sound;
 *   - the mix: about -14 LUFS (-16 to -12) with the true peak at or under
 *     -1 dBTP, where Reels, TikTok and Shorts play;
 *   - the cut: the sound has a hit where the picture has one. The ad has no
 *     voice, so what must stay together is the soundtrack and the cut list
 *     (src/whywait/cues.json): at each of the times below the sound must jump
 *     (by 3 dB or more) within a frame of the cue;
 *   - the breath before the two drops and the logo (4, 16 and 17 s) is really silent.
 *
 *   node scripts/whywait/check.mjs [video ...]
 * Exits 1 on a failure.
 */
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { loudness } from '../lib/check.mjs';
import { HERE } from '../lib/key.mjs';

const cues = JSON.parse(fs.readFileSync(path.join(HERE, 'src/whywait/cues.json'), 'utf8'));
const { cut: CUT, cue: CUE } = cues, SR = 44100, H = 220, HOP = H / SR, FRAME = 1 / 30;      // the sound is read 220 samples (5 ms) at a time
/** The hits the picture is cut to: name → seconds. */
const HITS = {
  'NOT ON PC.': CUE.stamp, 'PC PLAYERS': CUE.w1, 'WILL HAVE': CUE.w2, 'TO WAIT.': CUE.w3, 'WHY (the drop)': CUE.why, 'WAIT?': CUE.wait, 'LEVEL': CUE.level,
  'PERFECT TIME': CUE.perfect, 'RP SERVER.': CUE.server, 'the lights': CUE.cityLit, 'EXPERIENCE.': CUE.experience, 'the window lands': CUT.product,
  'BUILDS IT.': CUE.builds, 'Script ready': CUE.ready, 'the first tile': CUT.proof, "DON'T WAIT.": CUT.cta, 'START BUILDING.': CUE.building, 'the logo': CUE.logo,
};

const run = (bin, args) => spawnSync('npx', ['remotion', bin, ...args], { cwd: HERE, maxBuffer: 1 << 28 });
function probe(file) {
  const r = run('ffprobe', ['-v', 'error', '-show_entries', 'stream=codec_type,width,height,r_frame_rate,nb_frames:format=duration', '-of', 'json', file]);
  const j = JSON.parse(String(r.stdout)), v = j.streams.find(s => s.codec_type === 'video');
  return { width: v.width, height: v.height, fps: v.r_frame_rate, frames: +v.nb_frames, duration: +j.format.duration, audio: j.streams.some(s => s.codec_type === 'audio') };
}
function sound(file) {
  const r = run('ffmpeg', ['-v', 'error', '-i', file, '-vn', '-ac', '1', '-ar', String(SR), '-c:a', 'pcm_s16le', '-f', 'wav', '-']);
  const b = r.stdout; let o = 12;
  while (o + 8 <= b.length && b.toString('ascii', o, o + 4) !== 'data') o += 8 + b.readUInt32LE(o + 4);
  const x = new Float32Array((b.length - o - 8) >> 1);
  for (let i = 0; i < x.length; i++) x[i] = b.readInt16LE(o + 8 + i * 2) / 32768;
  return x;
}
/** How loud each 5 ms of the sound is, by its sample-to-sample change (so a click counts and a held bass note does not). */
function flux(x) {
  const e = new Float64Array(Math.floor(x.length / H));
  for (let k = 0; k < e.length; k++) { let s = 0; for (let i = Math.max(1, k * H); i < (k + 1) * H; i++) { const d = x[i] - x[i - 1]; s += d * d; } e[k] = s / H + 1e-12; }
  return e;
}
/** The sharpest rise near `t`: where it is, and by how many dB the 20 ms after it beat the 40 ms before. */
function rise(e, t) {
  let best = { at: t, db: -Infinity };
  for (let k = Math.round((t - 0.06) / HOP); k <= Math.round((t + 0.06) / HOP); k++) {
    if (k < 8 || k + 4 > e.length) continue;
    let after = 0, before = 0;
    for (let i = k; i < k + 4; i++) after += e[i] / 4;
    for (let i = k - 8; i < k; i++) before += e[i] / 8;
    const db = 10 * Math.log10(after / before);
    if (db > best.db) best = { at: k * HOP, db };
  }
  return best;
}

const videos = process.argv.length > 2 ? process.argv.slice(2) : ['out/why-wait-9x16.mp4', 'out/why-wait-16x9.mp4', 'out/why-wait-launch-9x16.mp4', 'out/why-wait-launch-16x9.mp4'];
let ok = true;
for (const v of videos) {
  const file = path.resolve(HERE, v);
  console.log(`\n=== ${path.relative(HERE, file)}`);
  const p = probe(file), size = `${p.width}x${p.height}`;
  const shape = (size === '1080x1920' || size === '1920x1080') && p.fps === '30/1' && p.frames === cues.duration * 30 && p.audio;
  console.log(`${size}, ${p.fps} fps, ${p.frames} frames, ${p.duration.toFixed(2)} s, ${p.audio ? 'with' : 'NO'} sound${shape ? '' : '  <-- expected 600 frames at 30 fps, 9:16 or 16:9, with sound'}`);
  const { lufs, truePeak } = loudness(file), loud = lufs >= -16 && lufs <= -12 && truePeak <= -1;
  console.log(`loudness ${lufs.toFixed(1)} LUFS, true peak ${truePeak.toFixed(1)} dBTP${loud ? '' : '  <-- outside -16..-12 LUFS / -1 dBTP'}`);
  const x = sound(file), e = flux(x);
  let synced = true;
  for (const [name, t] of Object.entries(HITS)) {
    const r = rise(e, t), off = r.at - t, good = Math.abs(off) <= FRAME && r.db >= 3;
    console.log(`  ${name.padEnd(18)} ${t.toFixed(2).padStart(5)} s   sound rises ${r.db.toFixed(0).padStart(3)} dB at ${off >= 0 ? '+' : ''}${(off * 1000).toFixed(0)} ms${good ? '' : '  <-- no hit within a frame'}`);
    synced &&= good;
  }
  let quiet = true;
  for (const drop of [CUT.turn, CUT.cta, CUE.logo]) {
    let pk = 0; for (let i = Math.round((drop - 0.03) * SR); i < Math.round((drop - 0.008) * SR); i++) pk = Math.max(pk, Math.abs(x[i]));
    const d = 20 * Math.log10(pk + 1e-9), good = d < -40;
    console.log(`  the breath before ${drop} s: ${d.toFixed(0)} dBFS${good ? '' : '  <-- not silent'}`);
    quiet &&= good;
  }
  ok &&= shape && loud && synced && quiet;
}
console.log(ok ? '\nall good' : '\nFAILED');
process.exit(ok ? 0 : 1);
