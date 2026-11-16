#!/usr/bin/env node
/**
 * Renders the submarine short.
 *
 *   node scripts/submarine/render.mjs            both videos and the review stills
 *   node scripts/submarine/render.mjs stills     only the stills
 *   node scripts/submarine/render.mjs video      only the videos
 *   node scripts/submarine/render.mjs at 3.5 9.1 [--wide]   one check frame per time given (seconds)
 *
 * Writes to out/:
 *   submarine-short-9x16.mp4   1080×1920, 30 fps (SubmarineShort)
 *   submarine-short-16x9.mp4   1920×1080, 30 fps (SubmarineShortWide)
 *   stills/submarine/1-hook.png … 6-brand.png and 7-end.png, from the vertical cut
 */
import path from 'node:path';
import { HERE } from '../lib/key.mjs';
import { renderShort } from '../lib/render.mjs';

const [mode = 'all', ...rest] = process.argv.slice(2);
await renderShort({
  entry: 'src/submarine/index.ts',
  videos: [['SubmarineShort', 'submarine-short-9x16.mp4'], ['SubmarineShortWide', 'submarine-short-16x9.mp4']],
  stills: () => [],
  stillsDir: path.join(HERE, 'out', 'stills', 'submarine'),
  mode, rest,
  ...(mode === 'all' || mode === 'stills' ? { stills: (await import('./stills.mjs')).STILLS } : {}),
});
