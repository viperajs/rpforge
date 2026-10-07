// Renders still frames with the safe-zone overlay into out/stills/, to check
// layout after editing src/config.ts without rendering whole videos.
//
//   node scripts/stills.mjs                     both versions, every 1.5 s
//   node scripts/stills.mjs VersionA 0 95 400   chosen frames of one version
import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition} from '@remotion/renderer';
import path from 'node:path';

const [id, ...frameArgs] = process.argv.slice(2);
const ids = id ? [id] : ['VersionA', 'VersionB'];
const inputProps = {showSafeZones: true};
// Remotion downloads its own headless Chrome; set this to use another one.
const browserExecutable = process.env.REMOTION_BROWSER_EXECUTABLE || null;

const serveUrl = await bundle({entryPoint: path.resolve('src/index.ts')});
for (const compId of ids) {
  const composition = await selectComposition({serveUrl, id: compId, inputProps, browserExecutable});
  const frames = frameArgs.length
    ? frameArgs.map(Number)
    : Array.from({length: Math.ceil(composition.durationInFrames / 45)}, (_, i) => i * 45);
  for (const frame of frames) {
    const output = `out/stills/${compId}-${String(frame).padStart(3, '0')}.png`;
    await renderStill({composition, serveUrl, frame, output, inputProps, browserExecutable});
    console.log(output);
  }
}
