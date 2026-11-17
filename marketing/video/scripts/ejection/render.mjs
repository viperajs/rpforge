#!/usr/bin/env node
/**
 * Renders the ejection short.
 *
 *   node scripts/ejection/render.mjs            both videos and the review stills
 *   node scripts/ejection/render.mjs stills     only the stills
 *   node scripts/ejection/render.mjs video      only the videos
 *   node scripts/ejection/render.mjs at 3.5 9.1 [--wide]   one check frame per time given (seconds)
 *
 * Writes to out/:
 *   ejection-short-9x16.mp4   1080×1920, 30 fps (EjectionShort)
 *   ejection-short-16x9.mp4   1920×1080, 30 fps (EjectionShortWide)
 *   stills/ejection/1-hook.png … 5-parachute.png and 6-end.png, from the vertical cut
 */
import path from 'node:path';
import { HERE } from '../lib/key.mjs';
import { renderShort } from '../lib/render.mjs';

const [mode = 'all', ...rest] = process.argv.slice(2);
await renderShort({
  entry: 'src/ejection/index.ts',
  videos: [['EjectionShort', 'ejection-short-9x16.mp4'], ['EjectionShortWide', 'ejection-short-16x9.mp4']],
  stills: () => [],
  stillsDir: path.join(HERE, 'out', 'stills', 'ejection'),
  mode, rest,
  ...(mode === 'all' || mode === 'stills' ? { stills: (await import('./stills.mjs')).STILLS } : {}),
});
