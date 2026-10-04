// Review stills for both cuts, bundled once. Default: one frame per scene,
// at the moment its content is complete. Or pass frames: node scripts/stills.mjs 40 232
import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition} from '@remotion/renderer';
import {mkdirSync} from 'node:fs';
import {resolve} from 'node:path';

const DEFAULT = [40, 117, 172, 232, 352, 410, 470, 532, 590];
const frames = process.argv.slice(2).map(Number).filter((n) => Number.isFinite(n));
const browserExecutable = process.env.REMOTION_BROWSER ?? '/opt/pw-browsers/chromium_headless_shell-1194/chrome-linux/headless_shell';
const serveUrl = await bundle({entryPoint: resolve('src/index.ts')});
mkdirSync('stills', {recursive: true});
for (const id of ['Square', 'Reels']) {
  const composition = await selectComposition({serveUrl, id, browserExecutable});
  for (const frame of frames.length ? frames : DEFAULT) {
    const output = `stills/${id.toLowerCase()}-${String(frame).padStart(3, '0')}.png`;
    await renderStill({serveUrl, composition, frame, output, browserExecutable});
    console.log(output);
  }
}
