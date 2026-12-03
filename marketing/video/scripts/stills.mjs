// Review stills: node scripts/stills.mjs 0 15 119 253 [--guides] [--scale 0.5]
// Writes .work/stills/f<frame>.jpg. Not part of the build.
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { renderStill } from '@remotion/renderer';
import { paths } from './lib/env.mjs';
import { browserExecutable, chromiumOptions, open } from './lib/remotion.mjs';

const args = process.argv.slice(2);
const guides = args.includes('--guides');
const scaleAt = args.indexOf('--scale');
const scale = scaleAt >= 0 ? Number(args[scaleAt + 1]) : 0.5;
const frames = args.filter((a, i) => /^\d+$/.test(a) && args[i - 1] !== '--scale').map(Number);
const dir = join(paths.work, 'stills');
mkdirSync(dir, { recursive: true });
const inputProps = { guides, audio: false };
const { serveUrl, composition } = await open(inputProps);
for (const frame of frames) {
  const output = join(dir, `f${String(frame).padStart(3, '0')}.jpg`);
  await renderStill({ serveUrl, composition, frame, output, imageFormat: 'jpeg', jpegQuality: 88, scale, inputProps, browserExecutable, chromiumOptions });
  console.log(output);
}
