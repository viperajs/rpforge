// One frame for every second of the finished video, on one sheet — what gets
// looked at before a render is called done.
//
//   node scripts/contact-sheet.mjs   →  out/contact-sheet.jpg (15 frames, 5 × 3)
import { execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { paths } from './lib/env.mjs';

const video = join(paths.out, 'rpforge-unaware-15s.mp4');
const sheet = join(paths.out, 'contact-sheet.jpg');
if (!existsSync(video)) {
  console.error('sheet: out/rpforge-unaware-15s.mp4 is missing — run scripts/render.mjs first.');
  process.exit(1);
}
// The frame each second starts on: 0, 30, … 420. Each tile is stamped with its
// second in the corner (the stamp is on the sheet only).
const font = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf';
const stamp = existsSync(font)
  ? `,drawtext=fontfile=${font}:text='%{eif\\:n\\:d}s':x=14:y=12:fontsize=30:fontcolor=white:box=1:boxcolor=black@0.65:boxborderw=8`
  : '';
execFileSync('ffmpeg', [
  '-y', '-loglevel', 'error', '-i', video,
  '-vf', `select='not(mod(n\\,30))',scale=432:-1${stamp},tile=5x3:padding=8:margin=8:color=0x16161c`,
  '-fps_mode', 'passthrough', '-frames:v', '1', '-q:v', '3', sheet,
]);
console.log(`sheet: wrote ${sheet}`);
