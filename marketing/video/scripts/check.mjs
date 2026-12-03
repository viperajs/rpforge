// The delivery checks: what the brief asks of the file, measured on the file.
//
//   node scripts/check.mjs   exits 1 when a hard requirement is not met
import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { paths } from './lib/env.mjs';

const video = join(paths.out, 'rpforge-unaware-15s.mp4');
const cover = join(paths.out, 'rpforge-unaware-15s-cover.jpg');
const sheet = join(paths.out, 'contact-sheet.jpg');
let failed = 0;
const ok = (pass, what) => { console.log(`${pass ? '  ok  ' : ' FAIL '} ${what}`); if (!pass) failed++; };

for (const f of [video, cover, sheet]) ok(existsSync(f), `${f.slice(paths.out.length + 1)} exists`);
if (existsSync(video)) {
  const probe = JSON.parse(spawnSync('ffprobe', ['-v', 'error', '-print_format', 'json', '-show_streams', '-show_format', video], { encoding: 'utf8' }).stdout);
  const v = probe.streams.find((s) => s.codec_type === 'video');
  const a = probe.streams.find((s) => s.codec_type === 'audio');
  const duration = Number(probe.format.duration);
  ok(v.width === 1080 && v.height === 1920, `1080 × 1920 (is ${v.width} × ${v.height})`);
  ok(v.avg_frame_rate === '30/1', `30 fps (is ${v.avg_frame_rate})`);
  ok(v.codec_name === 'h264' && v.pix_fmt === 'yuv420p', `H.264, yuv420p (is ${v.codec_name}, ${v.pix_fmt})`);
  ok(Number(v.nb_frames) === 450, `450 frames (is ${v.nb_frames})`);
  ok(duration <= 15.0, `no longer than 15.0 s (is ${duration.toFixed(3)} s)`);
  ok(!!a && a.codec_name === 'aac', `AAC audio (is ${a?.codec_name})`);
  const r = spawnSync('ffmpeg', ['-hide_banner', '-nostats', '-i', video, '-af', 'ebur128=peak=true', '-f', 'null', '-'], { encoding: 'utf8' });
  const tail = r.stderr.slice(r.stderr.lastIndexOf('Summary:'));
  const lufs = Number(/I:\s+(-?[\d.]+) LUFS/.exec(tail)?.[1]);
  const peak = Number(/Peak:\s+(-?[\d.]+) dBFS/.exec(tail)?.[1]);
  ok(Math.abs(lufs + 14) <= 0.5, `-14 LUFS integrated, within 0.5 (is ${lufs})`);
  ok(peak <= -1, `true peak at or under -1 dBTP (is ${peak})`);
  console.log(`       ${(statSync(video).size / 1e6).toFixed(1)} MB, ${(Number(probe.format.bit_rate) / 1e6).toFixed(1)} Mbit/s`);
}
const vo = JSON.parse(readFileSync(join(paths.data, 'vo.json'), 'utf8'));
console.log(`\n       voice: ${vo.take.voice.name} (${vo.take.voice.id}), ${vo.take.model}`);
if (vo.take.standIn) {
  console.log(` NOTE  that is a stand-in, not ${vo.take.wanted.name}: a scratch track.`);
}
if (vo.take.nonCommercial) {
  console.log(' NOTE  this take was made on a free ElevenLabs plan, which is non-commercial: the film is a draft.');
  console.log('       Before it runs as an ad, generate the final take on a paid plan:');
  console.log('       `npm run vo -- --fresh`, then `npm run build`.');
}
process.exit(failed ? 1 : 0);
