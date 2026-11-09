// Looks at the renders: duration, size, codecs; 8 frames per video to
// out/frames/; and whether each scene starts within 0.1 s of its voiceover
// line (the first sound after each scene start, from ffmpeg's silencedetect).

import { execFileSync, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, statSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const out = join(root, 'out');
const frames = join(out, 'frames');
mkdirSync(frames, { recursive: true });

const timeline = JSON.parse(readFileSync(join(out, 'timeline.json'), 'utf8'));
const timing = JSON.parse(readFileSync(join(root, 'public', 'audio', 'timing.json'), 'utf8'));
const placeholder = new Set(timing.lines.filter((l) => l.origin.startsWith('MISSING')).map((l) => l.id));

function probe(file) {
  const j = JSON.parse(execFileSync('ffprobe', ['-v', 'error', '-show_streams', '-show_format', '-of', 'json', file], { encoding: 'utf8' }));
  const v = j.streams.find((s) => s.codec_type === 'video');
  const a = j.streams.find((s) => s.codec_type === 'audio');
  return { duration: parseFloat(j.format.duration), video: `${v.codec_name} ${v.width}x${v.height} ${v.r_frame_rate}`, audio: a ? `${a.codec_name} ${a.sample_rate} Hz` : 'none' };
}

function speechStarts(file) {
  const r = spawnSync('ffmpeg', ['-hide_banner', '-nostdin', '-i', file, '-af', 'silencedetect=noise=-38dB:d=0.12', '-f', 'null', '-'], { encoding: 'utf8' });
  const ends = [...r.stderr.matchAll(/silence_end: ([\d.]+)/g)].map((m) => parseFloat(m[1]));
  return [0, ...ends];
}

let ok = true;
for (const name of ['script-checker-promo-9x16', 'script-checker-promo-16x9']) {
  const file = join(out, `${name}.mp4`);
  if (!existsSync(file)) { console.log(`${name}: not rendered`); ok = false; continue; }
  const p = probe(file);
  const mb = statSync(file).size / 1e6;
  console.log(`\n${name}.mp4  ${p.duration.toFixed(2)} s  ${mb.toFixed(1)} MB  ${p.video}  ${p.audio}${mb > 50 ? '  OVER 50 MB' : ''}`);
  if (mb > 50) ok = false;
  // 8 frames spread over the video.
  for (let i = 0; i < 8; i++) {
    const t = ((i + 0.5) / 8) * p.duration;
    execFileSync('ffmpeg', ['-hide_banner', '-nostdin', '-y', '-ss', t.toFixed(3), '-i', file, '-frames:v', '1', join(frames, `${name}-${i + 1}.png`)], { stdio: 'ignore' });
  }
  console.log(`  frames: out/frames/${name}-1..8.png`);
  // Scene start vs first sound after it.
  const starts = speechStarts(file);
  for (const s of timeline.scenes) {
    const t0 = s.from / timeline.fps;
    if (placeholder.has(s.id)) { console.log(`  scene ${s.id}: ${t0.toFixed(2)} s  (silence placeholder — no VO to align)`); continue; }
    const onset = starts.find((x) => x >= t0 - 0.05);
    const delta = onset === undefined ? NaN : onset - t0;
    const good = Math.abs(delta) <= 0.1;
    if (!good) ok = false;
    console.log(`  scene ${s.id}: starts ${t0.toFixed(2)} s, VO at ${onset?.toFixed(2)} s, Δ ${delta.toFixed(3)} s ${good ? 'ok' : 'OFF'}`);
  }
}
console.log(ok ? '\nall checks passed' : '\nsome checks failed');
process.exit(ok ? 0 : 1);
