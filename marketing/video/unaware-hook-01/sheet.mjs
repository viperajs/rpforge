// The contact sheet: the frame each second starts on, in one picture — what a
// reviewer looks at to see the whole film at once.
//
//   node unaware-hook-01/sheet.mjs            out/rpforge-unaware-hook-01-contact-sheet.jpg
//   node unaware-hook-01/sheet.mjs --guides   .work/…/contact-sheet-guides.jpg, the platform bands drawn in
import { join } from 'node:path';
import { FPS, H, SAFE, W, timeline } from './edit.mjs';
import { ensureDirs, ffmpeg, paths } from './lib/env.mjs';

const guides = process.argv.includes('--guides');
const tl = timeline();
const tiles = Math.ceil(tl.frames / FPS);
const cols = Math.min(8, tiles);
const rows = Math.ceil(tiles / cols);
const tw = guides ? 360 : 270;
const th = (tw * H) / W;
const k = tw / W;

ensureDirs();
const out = guides ? join(paths.work, 'contact-sheet-guides.jpg') : paths.sheet;
const bands = guides
  ? `drawbox=x=0:y=0:w=iw:h=${Math.round(SAFE.top * k)}:color=red@0.35:t=fill,drawbox=x=0:y=${Math.round((H - SAFE.bottom) * k)}:w=iw:h=${Math.round(SAFE.bottom * k)}:color=red@0.35:t=fill,`
  : '';
const label = `drawtext=text='%{eif\\:t\\:d} s':x=10:y=10:fontsize=${Math.round(tw / 12)}:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=6`;
const chain = (withLabel) => `select='not(mod(n\\,${FPS}))',scale=${tw}:${th}:flags=lanczos,${bands}${withLabel ? `${label},` : ''}tile=${cols}x${rows}:padding=6:margin=6:color=0x07070b`;
try {
  ffmpeg(['-i', paths.film, '-vf', chain(true), '-frames:v', '1', '-q:v', '3', '-update', '1', out]);
} catch {
  // An ffmpeg without a default font cannot label the tiles; the sheet is still the sheet.
  ffmpeg(['-i', paths.film, '-vf', chain(false), '-frames:v', '1', '-q:v', '3', '-update', '1', out]);
}
console.log(`sheet: ${out} — ${tiles} frames, one a second`);
