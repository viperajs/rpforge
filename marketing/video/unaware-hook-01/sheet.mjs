// The contact sheet: one frame of every second, in one picture — what a
// reviewer looks at to see the whole film at once. The frame is the same point
// of each second, chosen so that none of them is a frame of light on a cut.
//
//   node unaware-hook-01/sheet.mjs            out/rpforge-unaware-hook-01-contact-sheet.jpg
//   node unaware-hook-01/sheet.mjs --guides   .work/…/contact-sheet-guides.jpg, the platform bands drawn in
import { join } from 'node:path';
import { FLASH, FPS, H, SAFE, W, timeline } from './edit.mjs';
import { ensureDirs, ffmpeg, paths } from './lib/env.mjs';

const guides = process.argv.includes('--guides');
const tl = timeline();
const lit = (n) => tl.cuts.some((cut) => n >= cut - FLASH.before.length && n < cut + FLASH.after.length);
const sampled = (offset) => Array.from({ length: Math.ceil(tl.frames / FPS) }, (_, i) => i * FPS + offset).filter((n) => n < tl.frames);
const offset = [FPS / 2, FPS / 3, (2 * FPS) / 3, FPS / 6, (5 * FPS) / 6, 0].map(Math.round).find((o) => !sampled(o).some(lit)) ?? 0;
const tiles = sampled(offset).length;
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
const label = `drawtext=text='%{eif\\:t\\:d}.%{eif\\:mod(t*10\\,10)\\:d} s':x=10:y=10:fontsize=${Math.round(tw / 12)}:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=6`;
const chain = (withLabel) => `select='eq(mod(n\\,${FPS})\\,${offset})',scale=${tw}:${th}:flags=lanczos,${bands}${withLabel ? `${label},` : ''}tile=${cols}x${rows}:padding=6:margin=6:color=0x07070b`;
try {
  ffmpeg(['-i', paths.film, '-vf', chain(true), '-frames:v', '1', '-q:v', '3', '-update', '1', out]);
} catch {
  // An ffmpeg without a default font cannot label the tiles; the sheet is still the sheet.
  ffmpeg(['-i', paths.film, '-vf', chain(false), '-frames:v', '1', '-q:v', '3', '-update', '1', out]);
}
console.log(`sheet: ${out} — ${tiles} frames, one a second (frame ${offset} of each)`);
