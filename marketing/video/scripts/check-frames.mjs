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

const TARGETS = [
  { name: 'script-checker-promo-9x16', timing: 'public/audio/timing.json' },
  { name: 'script-checker-promo-16x9', timing: 'public/audio/timing.json' },
  { name: 'script-checker-showreel-9x16', timing: 'public/audio/showreel/timing.json' },
  { name: 'script-checker-showreel-16x9', timing: 'public/audio/showreel/timing.json' },
];

function probe(file) {
  const j = JSON.parse(execFileSync('ffprobe', ['-v', 'error', '-show_streams', '-show_format', '-of', 'json', file], { encoding: 'utf8' }));
  const v = j.streams.find((s) => s.codec_type === 'video');
  const a = j.streams.find((s) => s.codec_type === 'audio');
  return { duration: parseFloat(j.format.duration), video: `${v.codec_name} ${v.width}x${v.height} ${v.r_frame_rate}`, audio: a ? `${a.codec_name} ${a.sample_rate} Hz` : 'none' };
}

/** Brightest luma (0–255) inside a band of a frame: text in a band shows up as a high value. */
function peakLuma(file, crop) {
  const r = spawnSync('ffmpeg', ['-hide_banner', '-nostdin', '-i', file, '-vf', `crop=${crop},signalstats,metadata=print:key=lavfi.signalstats.YMAX`, '-f', 'null', '-'], { encoding: 'utf8' });
  const m = r.stderr.match(/lavfi\.signalstats\.YMAX=(\d+)/);
  return m ? parseInt(m[1], 10) : NaN;
}

// Nothing brighter than this may sit in a band that must stay empty: the
// backdrop glow and the grain stay well under it, any text goes far over.
const EMPTY_MAX_LUMA = 90;

/** The bands that must stay empty of text, per format. The 9:16 unsafe zones
 * are the top 220 px and bottom 420 px; 16:9 has no such rule, so there we
 * only check that nothing is cut at the frame's edges. */
function emptyBands(name) {
  if (name.includes('9x16')) return { 'top 220 px': '1080:220:0:0', 'bottom 420 px': '1080:420:0:1500' };
  return { 'bottom 24 px': '1920:24:0:1056', 'left 24 px': '24:1080:0:0', 'right 24 px': '24:1080:1896:0' };
}

function speechStarts(file) {
  const r = spawnSync('ffmpeg', ['-hide_banner', '-nostdin', '-i', file, '-af', 'silencedetect=noise=-38dB:d=0.12', '-f', 'null', '-'], { encoding: 'utf8' });
  const ends = [...r.stderr.matchAll(/silence_end: ([\d.]+)/g)].map((m) => parseFloat(m[1]));
  return [0, ...ends];
}

let ok = true;
for (const { name, timing: timingPath } of TARGETS) {
  const file = join(out, `${name}.mp4`);
  if (!existsSync(file)) { console.log(`\n${name}: not rendered`); if (name.includes('promo')) ok = false; continue; }
  const timeline = JSON.parse(readFileSync(join(out, `${name}.timeline.json`), 'utf8'));
  const timing = JSON.parse(readFileSync(join(root, timingPath), 'utf8'));
  const placeholder = new Set(timing.lines.filter((l) => l.origin.startsWith('MISSING')).map((l) => l.id));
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
  // Safe zones: every extracted frame's unsafe bands hold no text.
  for (const [band, crop] of Object.entries(emptyBands(name))) {
    const peaks = [];
    for (let i = 1; i <= 8; i++) peaks.push(peakLuma(join(frames, `${name}-${i}.png`), crop));
    const worst = Math.max(...peaks);
    const good = worst <= EMPTY_MAX_LUMA;
    if (!good) ok = false;
    console.log(`  ${band}: peak luma per frame ${peaks.join(' ')} (limit ${EMPTY_MAX_LUMA}) ${good ? 'empty' : 'SOMETHING THERE'}`);
  }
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
