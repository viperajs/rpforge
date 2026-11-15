#!/usr/bin/env node
/**
 * Renders the forge short.
 *
 *   node scripts/render.mjs            both videos and the review stills
 *   node scripts/render.mjs stills     only the stills
 *   node scripts/render.mjs video      only the videos
 *   node scripts/render.mjs at 3.5 9.1 one still per time given (seconds), for checking
 *
 * Writes to out/:
 *   forge-short-9x16.mp4   1080×1920, 30 fps (ForgeShort)
 *   forge-short-16x9.mp4   1920×1080, 30 fps (ForgeShortWide)
 *   stills/1-forge.png … 5-brand.png and 6-end.png, from the vertical cut
 *
 * The browser: REMOTION_BROWSER if set, else a Playwright headless shell under
 * /opt/pw-browsers when there is one, else the one Remotion downloads itself.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { bundle } from '@remotion/bundler';
import { renderMedia, renderStill, selectComposition } from '@remotion/renderer';

const HERE = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const OUT = path.join(HERE, 'out');

function browser() {
  if (process.env.REMOTION_BROWSER) return process.env.REMOTION_BROWSER;
  const root = '/opt/pw-browsers';
  if (!fs.existsSync(root)) return null;
  for (const d of fs.readdirSync(root).filter(n => n.startsWith('chromium_headless_shell')).sort().reverse()) {
    const p = path.join(root, d, 'chrome-headless-shell-linux64', 'chrome-headless-shell');
    if (fs.existsSync(p)) return p;
  }
  return null;
}

const [mode = 'all', ...rest] = process.argv.slice(2);
const browserExecutable = browser();
const serveUrl = await bundle({ entryPoint: path.join(HERE, 'src', 'index.ts') });
fs.mkdirSync(path.join(OUT, 'stills'), { recursive: true });

// The scenes' times, read from the bundle's own timing so they follow the take.
const vertical = await selectComposition({ serveUrl, id: 'ForgeShort', browserExecutable });

async function still(t, file, comp = vertical) {
  await renderStill({ composition: comp, serveUrl, output: file, frame: Math.min(comp.durationInFrames - 1, Math.round(t * comp.fps)), browserExecutable });
  console.log(`${path.relative(HERE, file)}  (${t.toFixed(2)} s)`);
}

if (mode === 'at') {
  const wide = rest.includes('--wide');
  const comp = wide ? await selectComposition({ serveUrl, id: 'ForgeShortWide', browserExecutable }) : vertical;
  for (const s of rest.filter(x => x !== '--wide')) await still(+s, path.join(OUT, 'stills', `check-${wide ? 'wide-' : ''}${s}.png`), comp);
  process.exit(0);
}
if (mode === 'all' || mode === 'stills') {
  // One frame per scene, each where its idea is on screen, and the last frame.
  const { STILLS } = await import(path.join(HERE, 'scripts', 'stills.mjs'));
  for (const [name, t] of STILLS) await still(t, path.join(OUT, 'stills', `${name}.png`));
}
if (mode === 'all' || mode === 'video') {
  for (const [id, file] of [['ForgeShort', 'forge-short-9x16.mp4'], ['ForgeShortWide', 'forge-short-16x9.mp4']]) {
    const composition = await selectComposition({ serveUrl, id, browserExecutable });
    let last = -1;
    await renderMedia({
      composition, serveUrl, codec: 'h264', crf: 18, audioCodec: 'aac', audioBitrate: '192k',
      outputLocation: path.join(OUT, file), browserExecutable,
      onProgress: ({ progress }) => { const p = Math.floor(progress * 10); if (p !== last) { last = p; process.stdout.write(`${file} ${p * 10}%\n`); } },
    });
  }
}
