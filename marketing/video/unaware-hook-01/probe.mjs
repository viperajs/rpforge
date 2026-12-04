// A look at the raw clips before cutting them: what each file is, where it
// moves and where it is dead, and a picture of every sixth frame and of its
// sound. Changes nothing; the trims are then set by hand in edit.mjs.
//
//   node unaware-hook-01/probe.mjs
//
// Writes .work/…/probe/clipN-frames.jpg (frame numbers at 30 fps, as edit.mjs
// counts them) and clipN-sound.png (spectrogram over waveform).
import { spawnSync } from 'node:child_process';
import { mkdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { CLIPS, FPS } from './edit.mjs';
import { ffmpeg, ffprobe, paths, requireClips } from './lib/env.mjs';

requireClips();
const dir = join(paths.work, 'probe');
mkdirSync(dir, { recursive: true });
const TW = 64;
const TH = 114;

CLIPS.forEach((clip, i) => {
  const file = paths.clip(i);
  const info = ffprobe(file);
  const v = info.streams.find((s) => s.codec_type === 'video');
  const a = info.streams.find((s) => s.codec_type === 'audio');
  console.log(`\n${clip.file} — ${(statSync(file).size / 1e6).toFixed(1)} MB`);
  console.log(`  picture  ${v.codec_name} ${v.width} × ${v.height}, ${v.r_frame_rate} fps, ${Number(info.format.duration).toFixed(3)} s, ${v.nb_read_frames} frames, ${v.pix_fmt}`);
  console.log(`  sound    ${a ? `${a.codec_name} ${a.sample_rate} Hz, ${a.channels} ch` : 'none'}`);

  // Motion: how much each 30 fps frame differs from the one before it.
  const raw = spawnSync('ffmpeg', ['-v', 'error', '-i', file, '-vf', `fps=${FPS},scale=${TW}:${TH},format=gray`, '-f', 'rawvideo', '-'], { maxBuffer: 1 << 28 }).stdout;
  const frames = Math.floor(raw.length / (TW * TH));
  const motion = [0];
  for (let f = 1; f < frames; f++) {
    let d = 0;
    for (let p = 0; p < TW * TH; p++) d += Math.abs(raw[f * TW * TH + p] - raw[(f - 1) * TW * TH + p]);
    motion.push(d / (TW * TH));
  }
  const sorted = [...motion.slice(1)].sort((x, y) => x - y);
  const median = sorted[sorted.length >> 1] || 0;
  const dead = (f) => motion[f] < Math.max(0.25, median * 0.3);
  let head = 1;
  while (head < frames && dead(head)) head++;
  let tail = frames - 1;
  while (tail > head && dead(tail)) tail--;
  const peaks = motion.map((m, f) => [m, f]).filter(([, f]) => f > 0).sort((x, y) => y[0] - x[0]).slice(0, 6).map(([m, f]) => `${f} (${m.toFixed(1)})`);
  const marks = ' ▁▂▃▄▅▆▇█';
  const top = Math.max(...motion, 1e-6);
  console.log(`  frames at ${FPS} fps: ${frames}; motion, median ${median.toFixed(2)}:`);
  for (let f = 0; f < frames; f += 60) {
    console.log(`    ${String(f).padStart(3)}  ${motion.slice(f, f + 60).map((m) => marks[Math.min(8, Math.round((m / top) * 8))]).join('')}`);
  }
  console.log(`  still at the start: ${head > 1 ? `frames 0–${head - 1}` : 'frame 0 only'}; still at the end: ${tail < frames - 1 ? `frames ${tail + 1}–${frames - 1}` : 'none'}`);
  console.log(`  most motion on frames ${peaks.join(', ')}`);
  console.log(`  edit.mjs now uses frames ${clip.in}–${clip.in + clip.frames - 1}${clip.in + clip.frames > frames ? '  ← past the end of the clip!' : ''}`);

  const strip = join(dir, `clip${i + 1}-frames.jpg`);
  const label = `drawtext=text='%{eif\\:n*6\\:d}':x=8:y=8:fontsize=26:fontcolor=white:box=1:boxcolor=black@0.65:boxborderw=5`;
  ffmpeg(['-i', file, '-vf', `fps=${FPS},select='not(mod(n\\,6))',scale=270:480:force_original_aspect_ratio=increase,crop=270:480,${label},tile=9x3:padding=4:margin=4`, '-frames:v', '1', '-q:v', '3', '-update', '1', strip]);
  console.log(`  ${strip}`);
  if (a) {
    const sound = join(dir, `clip${i + 1}-sound.png`);
    ffmpeg(['-i', file, '-filter_complex', '[0:a]asplit[x][y];[x]showspectrumpic=s=1500x420:legend=0:scale=log:stop=10000[s];[y]showwavespic=s=1500x160:colors=0xf97316[w];[s][w]vstack', '-frames:v', '1', '-update', '1', sound]);
    console.log(`  ${sound}`);
  }
});
