// Review stills of the short: one PNG per moment of the timeline, into
// out/frames/gta6-quiet-city/. With --guide the parts of the frame Shorts
// covers with its own UI are tinted, into out/frames/gta6-quiet-city-guide/.
//
//   node scripts/stills.mjs            # one still per caption
//   node scripts/stills.mjs --guide
//   node scripts/stills.mjs 0 8.5 12   # other moments, in seconds
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition} from '@remotion/renderer';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const guide = args.includes('--guide');
const asked = args.filter((a) => a !== '--guide').map(Number).filter((n) => Number.isFinite(n));
const seconds = asked.length ? asked : [1, 3, 6, 9.8, 12, 13.9, 15.4, 17.4, 19];

const id = 'Gta6QuietCity';
const inputProps = {showSafeArea: guide};
const browserExecutable = process.env.REMOTION_CHROME_EXECUTABLE || null;
const outDir = path.join(root, 'out', 'frames', guide ? 'gta6-quiet-city-guide' : 'gta6-quiet-city');

const serveUrl = await bundle({
  entryPoint: path.join(root, 'src', 'index.ts'),
  publicDir: path.join(root, 'assets'),
});
const composition = await selectComposition({serveUrl, id, inputProps, browserExecutable});

for (const s of seconds) {
  const frame = Math.min(composition.durationInFrames - 1, Math.round(s * composition.fps));
  const name = `${String(s).replace('.', '_').padStart(2, '0')}s.png`;
  const output = path.join(outDir, name);
  await renderStill({composition, serveUrl, output, frame, inputProps, browserExecutable, imageFormat: 'png'});
  console.log(`${s}s (frame ${frame}) -> ${path.relative(root, output)}`);
}
