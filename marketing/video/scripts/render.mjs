// Renders both formats to out/ plus a poster PNG each, and writes
// out/timeline.json (scene starts) for scripts/check-frames.mjs.
//
//   CHROME_PATH=/path/to/chrome node scripts/render.mjs [--only 9x16|16x9]

import { bundle } from '@remotion/bundler';
import { renderMedia, renderStill, selectComposition } from '@remotion/renderer';
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { FPS, buildTimeline } from '../src/timeline.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const out = join(root, 'out');
mkdirSync(out, { recursive: true });

const only = process.argv.includes('--only') ? process.argv[process.argv.indexOf('--only') + 1] : null;
const browserExecutable = process.env.CHROME_PATH || null;
const chromiumOptions = { gl: 'angle', headless: true };

for (const f of ['public/shots/meta.json', 'src/generated/snippet.json']) {
  if (!existsSync(join(root, f))) {
    console.error(`${f} is missing — run npm run vo / npm run shots / node scripts/highlight.mjs first.`);
    process.exit(1);
  }
}

console.log('bundling…');
execFileSync('node', [join(root, 'scripts', 'highlight.mjs')], { stdio: 'inherit' });
const serveUrl = await bundle({ entryPoint: join(root, 'src', 'index.ts'), publicDir: join(root, 'public') });

export const TARGETS = [
  { id: 'Checker-9x16', name: 'script-checker-promo-9x16', timing: 'public/audio/timing.json' },
  { id: 'Checker-16x9', name: 'script-checker-promo-16x9', timing: 'public/audio/timing.json' },
  { id: 'Showreel-9x16', name: 'script-checker-showreel-9x16', timing: 'public/audio/showreel/timing.json' },
  { id: 'Showreel-16x9', name: 'script-checker-showreel-16x9', timing: 'public/audio/showreel/timing.json' },
];
const wanted = TARGETS.filter((t) => (!only || t.id.includes(only)) && existsSync(join(root, t.timing)));
if (!wanted.length) { console.error('nothing to render: run npm run vo (and npm run vo -- --set showreel) first'); process.exit(1); }

for (const t of wanted) {
  const timing = JSON.parse(readFileSync(join(root, t.timing), 'utf8'));
  const { scenes, durationInFrames } = buildTimeline(timing, FPS);
  writeFileSync(join(out, `${t.name}.timeline.json`), JSON.stringify({ fps: FPS, durationInFrames, scenes }, null, 2));
  const composition = await selectComposition({ serveUrl, id: t.id, browserExecutable, chromiumOptions });
  const outputLocation = join(out, `${t.name}.mp4`);
  console.log(`rendering ${t.id}: ${composition.width}x${composition.height}, ${composition.durationInFrames} frames`);
  let last = -1;
  await renderMedia({
    composition, serveUrl, codec: 'h264', audioCodec: 'aac', crf: 20, pixelFormat: 'yuv420p',
    outputLocation, browserExecutable, chromiumOptions, imageFormat: 'jpeg', jpegQuality: 92,
    x264Preset: 'slow',
    onProgress: ({ progress }) => {
      const pct = Math.floor(progress * 10) * 10;
      if (pct !== last) { last = pct; process.stdout.write(`  ${pct}%\n`); }
    },
  });
  // Poster: the middle of scene 2 — the real UI with the pasted resource.
  const s2 = scenes[1] ?? scenes[0];
  const frame = s2.from + Math.round(s2.durationInFrames * 0.45);
  await renderStill({
    composition, serveUrl, output: join(out, `${t.name}-poster.png`), frame, browserExecutable, chromiumOptions, imageFormat: 'png',
  });
  console.log(`wrote ${outputLocation} and its poster (frame ${frame})`);
}
