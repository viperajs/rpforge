// Renders with Remotion's API, one bundle and one browser for everything:
//   node scripts/render.mjs stills <9x16|16x9> <frame,frame,…> [scale]   → build/stills/
//   node scripts/render.mjs sheet  <9x16|16x9> [scale]                   → build/sheet-<cut>/ (1 frame/s)
//   node scripts/render.mjs video  <9x16|16x9>                           → build/<cut>-silent.mp4
//   node scripts/render.mjs cover  <9x16|16x9>                           → out/…-<cut>.jpg
//   node scripts/render.mjs probe  <9x16|16x9> <frame,frame,…>          → the [data-probe] boxes (src/lib/focus.tsx)
import { createRequire } from 'node:module';
import { mkdirSync } from 'node:fs';
import path from 'node:path';
import { bundle } from '@remotion/bundler';
import { openBrowser, renderMedia, renderStill, selectComposition } from '@remotion/renderer';

const require = createRequire(import.meta.url);
const { webpackOverride, browserExecutable } = require('../webpack.cjs');
const here = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const [mode, cut = '9x16', arg, arg2] = process.argv.slice(2);
const id = (mode === 'cover' ? 'Cover-' : 'Explainer-') + cut;

const serveUrl = await bundle({ entryPoint: path.join(here, 'src/index.ts'), webpackOverride });
const browser = await openBrowser('chrome', { browserExecutable, chromiumOptions: { gl: 'swangle' } });
const composition = await selectComposition({ serveUrl, id, puppeteerInstance: browser, browserExecutable });

async function stills(frames, dir, scale) {
  mkdirSync(dir, { recursive: true });
  for (const frame of frames) {
    const output = path.join(dir, `${cut}-${String(frame).padStart(5, '0')}.jpg`);
    await renderStill({ composition, serveUrl, output, frame, puppeteerInstance: browser, imageFormat: 'jpeg', jpegQuality: 85, scale, browserExecutable });
    console.log(output);
  }
}

if (mode === 'probe') {
  // Each frame's on-screen centres of the elements a scene marks with data-probe.
  const out = path.join(here, 'build/probe');
  mkdirSync(out, { recursive: true });
  for (const frame of arg.split(',').map(Number)) {
    await renderStill({
      composition, serveUrl, output: path.join(out, `${cut}-${frame}.jpg`), frame, puppeteerInstance: browser, imageFormat: 'jpeg',
      scale: 0.25, browserExecutable, inputProps: { probe: true },
      onBrowserLog: (log) => { if (log.text.startsWith('PROBE')) console.log(log.text); },
    });
  }
} else if (mode === 'stills') {
  await stills(arg.split(',').map(Number), path.join(here, 'build/stills'), Number(arg2 ?? 0.5));
} else if (mode === 'sheet') {
  const frames = [];
  for (let f = 0; f < composition.durationInFrames; f += composition.fps) frames.push(f);
  await stills(frames, path.join(here, `build/sheet-${cut}`), Number(arg ?? 0.35));
} else if (mode === 'video') {
  const output = path.join(here, `build/${cut}-silent.mp4`);
  let last = -1;
  await renderMedia({
    composition, serveUrl, codec: 'h264', outputLocation: output, muted: true, puppeteerInstance: browser, browserExecutable,
    imageFormat: 'jpeg', jpegQuality: 95, crf: 16, pixelFormat: 'yuv420p', colorSpace: 'bt709', x264Preset: 'slow',
    concurrency: Number(process.env.REMOTION_CONCURRENCY ?? 4),
    onProgress: ({ progress }) => { const p = Math.floor(progress * 20); if (p !== last) { last = p; console.log(`${cut} ${p * 5}%`); } },
  });
  console.log(output);
} else if (mode === 'cover') {
  mkdirSync(path.join(here, 'out'), { recursive: true });
  const output = path.join(here, `out/rpforge-unaware-explainer-${cut}.jpg`);
  await renderStill({ composition, serveUrl, output, frame: 0, puppeteerInstance: browser, imageFormat: 'jpeg', jpegQuality: 92, browserExecutable });
  console.log(output);
} else {
  console.error('mode: stills | sheet | video | cover');
  process.exitCode = 2;
}
await browser.close({ silent: true });
