#!/usr/bin/env node
/**
 * Renders the "Why wait?" ad.
 *
 *   node scripts/whywait/render.mjs                 both cuts of both variants, and the review stills
 *   node scripts/whywait/render.mjs stills          only the stills
 *   node scripts/whywait/render.mjs video           only the videos
 *   node scripts/whywait/render.mjs video --only=launch-9x16     only the videos whose file name has that in it
 *   node scripts/whywait/render.mjs at 0.1 4.2 [--wide] [--launch]   one check frame per time given (seconds)
 *
 * Writes to out/:
 *   why-wait-9x16.mp4 / why-wait-16x9.mp4                 "GTA 6 is coming"   (WhyWait, WhyWaitWide)
 *   why-wait-launch-9x16.mp4 / why-wait-launch-16x9.mp4   "GTA 6 is here"     (WhyWaitLaunch, WhyWaitLaunchWide)
 *   stills/whywait/*.jpg, from the vertical "coming" cut
 *
 * Only the check frames go through the shared renderShort. The rest is done
 * here, because the ad has film grain over every frame and pushes in slowly
 * on detailed art in every shot:
 *   - the review stills are written as JPEG (a grainy PNG is 2 MB a frame);
 *   - the videos are encoded at CRF 23 with the slow preset, about 8 MB each.
 *     The shorts' CRF 18 made them 15 MB, with no difference to see on the
 *     type or the gradients at full size; the apps re-encode uploads anyway.
 *     WW_CRF=18 gives the larger files.
 */
import fs from 'node:fs';
import path from 'node:path';
import { bundle } from '@remotion/bundler';
import { renderMedia, renderStill, selectComposition } from '@remotion/renderer';
import { HERE } from '../lib/key.mjs';
import { renderShort } from '../lib/render.mjs';
import { STILLS } from './stills.mjs';

const CRF = +(process.env.WW_CRF || 23);
let [mode = 'all', ...rest] = process.argv.slice(2);
const flag = name => (rest.find(x => x.startsWith(`--${name}=`)) || '').slice(name.length + 3);
const launch = rest.includes('--launch'), only = flag('only'), frames = flag('frames');     // --frames=180-270 renders a part, for a quick look
rest = rest.filter(x => !x.startsWith('--') || x === '--wide');
const coming = [['WhyWait', 'why-wait-9x16.mp4'], ['WhyWaitWide', 'why-wait-16x9.mp4']];
const here = [['WhyWaitLaunch', 'why-wait-launch-9x16.mp4'], ['WhyWaitLaunchWide', 'why-wait-launch-16x9.mp4']];
const entry = 'src/whywait/index.ts', stillsDir = path.join(HERE, 'out', 'stills', 'whywait');

if (mode === 'at') {
  await renderShort({ entry, videos: launch ? here : coming, stills: () => [], stillsDir, mode, rest });
} else {
  // the same browser the shared renderer picks: REMOTION_BROWSER, else a Playwright headless shell, else Remotion's own
  const shell = () => {
    if (process.env.REMOTION_BROWSER) return process.env.REMOTION_BROWSER;
    const root = '/opt/pw-browsers';
    if (!fs.existsSync(root)) return null;
    for (const d of fs.readdirSync(root).filter(n => n.startsWith('chromium_headless_shell')).sort().reverse()) {
      const p = path.join(root, d, 'chrome-headless-shell-linux64', 'chrome-headless-shell');
      if (fs.existsSync(p)) return p;
    }
    return null;
  };
  const browserExecutable = shell(), serveUrl = await bundle({ entryPoint: path.join(HERE, entry) });
  if (mode === 'all' || mode === 'stills') {
    const composition = await selectComposition({ serveUrl, id: coming[0][0], browserExecutable });
    fs.mkdirSync(stillsDir, { recursive: true });
    for (const [name, t] of STILLS()) {
      const output = path.join(stillsDir, `${name}.jpg`);
      await renderStill({ composition, serveUrl, output, frame: Math.round(t * composition.fps), imageFormat: 'jpeg', jpegQuality: 92, browserExecutable });
      console.log(`${path.relative(HERE, output)}  (${t.toFixed(2)} s)`);
    }
  }
  if (mode === 'all' || mode === 'video') {
    for (const [id, file] of [...coming, ...here].filter(([, f]) => f.includes(only))) {
      const composition = await selectComposition({ serveUrl, id, browserExecutable });
      let last = -1;
      await renderMedia({
        composition, serveUrl, codec: 'h264', crf: CRF, x264Preset: 'slow', audioCodec: 'aac', audioBitrate: '192k', browserExecutable,
        outputLocation: path.join(HERE, 'out', file), frameRange: frames ? frames.split('-').map(Number) : null,
        onProgress: ({ progress }) => { const p = Math.floor(progress * 10); if (p !== last) { last = p; process.stdout.write(`${file} ${p * 10}%\n`); } },
      });
      console.log(`out/${file}  ${(fs.statSync(path.join(HERE, 'out', file)).size / 1048576).toFixed(1)} MB`);
    }
  }
}
