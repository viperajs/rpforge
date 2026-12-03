// Review montage: node scripts/montage.mjs <name> <cols> <frame>...  → .work/<name>.jpg
// (the stills must exist: scripts/stills.mjs). Not part of the build.
import { execFileSync } from 'node:child_process';
import { copyFileSync, mkdirSync, rmSync } from 'node:fs';
import { join } from 'node:path';
import { paths } from './lib/env.mjs';

const [name, cols, ...frames] = process.argv.slice(2);
const dir = join(paths.work, 'stills');
const seq = join(paths.work, 'seq');
rmSync(seq, { recursive: true, force: true });
mkdirSync(seq, { recursive: true });
frames.forEach((f, i) => copyFileSync(join(dir, `f${String(f).padStart(3, '0')}.jpg`), join(seq, `${String(i).padStart(3, '0')}.jpg`)));
const rows = Math.ceil(frames.length / Number(cols));
execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', '1', '-i', join(seq, '%03d.jpg'), '-vf', `scale=300:-1,tile=${cols}x${rows}:padding=4:color=0x333333`, '-frames:v', '1', '-q:v', '3', join(paths.work, `${name}.jpg`)]);
console.log(join(paths.work, `${name}.jpg`), frames.join(' '));
