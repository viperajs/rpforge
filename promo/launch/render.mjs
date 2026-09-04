#!/usr/bin/env node
/**
 * Renders promo/launch/scene.html to an MP4, frame by frame.
 *
 * The scene is a pure function of time — `window.seek(t)` derives every
 * visual from t — so we step it deterministically instead of screen-recording
 * playback. That means the render never drops or duplicates a frame no matter
 * how slow the machine is, and re-running it produces a byte-identical video.
 *
 *   node promo/launch/render.mjs                 # both formats
 *   node promo/launch/render.mjs --format wide   # 1920x1080 only
 *   node promo/launch/render.mjs --format tall   # 1080x1920 only
 *
 * Needs playwright-core + ffmpeg-static (install anywhere, see README).
 * Brand fonts are downloaded once into .fonts-cache/ (gitignored).
 */
import { chromium } from 'playwright-core';
import ffmpegPath from 'ffmpeg-static';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const CACHE = path.join(HERE, '.fonts-cache');
const OUT = path.resolve(HERE, '..');

const FORMATS = {
  wide: { w: 1920, h: 1080, file: 'rpforge-launch.mp4',                cover: 'covers/launch.png',       coverT: 34.9 },
  tall: { w: 1080, h: 1920, file: 'shorts/rpforge-launch-short.mp4',   cover: 'covers/launch-short.png', coverT: 34.9 },
};

/* Each weight is fetched on its own so the file→weight mapping is explicit;
   Google's css2 bundles them otherwise and fontconfig guesses. */
const FONTS = [
  ['Outfit', 400], ['Outfit', 600], ['Outfit', 700], ['Outfit', 800], ['Outfit', 900],
  ['Inter', 400], ['Inter', 500], ['Inter', 600], ['Inter', 700],
  ['JetBrains Mono', 400], ['JetBrains Mono', 500],
];

async function ensureFonts() {
  await fs.mkdir(CACHE, { recursive: true });
  const faces = [];
  for (const [family, weight] of FONTS) {
    const slug = `${family.toLowerCase().replace(/\s+/g, '-')}-${weight}.ttf`;
    const dest = path.join(CACHE, slug);
    if (!(await fs.stat(dest).catch(() => null))) {
      const q = `https://fonts.googleapis.com/css2?family=${encodeURIComponent(family).replace(/%20/g, '+')}:wght@${weight}`;
      // A plain UA makes Google serve TTF, which Chromium loads from file:// without fuss.
      const css = await (await fetch(q, { headers: { 'User-Agent': 'Mozilla/5.0' } })).text();
      const url = css.match(/https:\/\/fonts\.gstatic\.com[^)]+/)?.[0];
      if (!url) throw new Error(`no font url for ${family} ${weight}`);
      const buf = Buffer.from(await (await fetch(url)).arrayBuffer());
      await fs.writeFile(dest, buf);
      console.log(`  fetched ${slug} (${(buf.length / 1024).toFixed(0)} KB)`);
    }
    faces.push(`@font-face{font-family:'${family}';font-style:normal;font-weight:${weight};` +
               `src:url('.fonts-cache/${slug}') format('truetype');}`);
  }
  return faces.join('\n');
}

async function render(fmtName, fontCss) {
  const F = FORMATS[fmtName];
  const dest = path.join(OUT, F.file);
  await fs.mkdir(path.dirname(dest), { recursive: true });
  await fs.mkdir(path.dirname(path.join(OUT, F.cover)), { recursive: true });

  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH || '/opt/pw-browsers/chromium',
    args: ['--force-device-scale-factor=1', '--font-render-hinting=none',
           '--disable-lcd-text', '--hide-scrollbars'],
  });
  const page = await browser.newPage({ viewport: { width: F.w, height: F.h }, deviceScaleFactor: 1 });
  await page.goto(pathToFileURL(path.join(HERE, 'scene.html')).href, { waitUntil: 'load' });
  await page.addStyleTag({ content: fontCss });
  await page.evaluate((f) => { document.documentElement.dataset.format = f; }, fmtName);
  await page.evaluate(() => document.fonts.ready);
  await page.evaluate(() => Promise.all(
    [...document.images].map(i => i.complete ? null : new Promise(r => { i.onload = i.onerror = r; }))));
  await page.evaluate(() => window.dispatchEvent(new Event('resize')));

  const { DURATION, FPS } = await page.evaluate(() => window.__meta);
  const frames = Math.round(DURATION * FPS);

  const ff = spawn(ffmpegPath, [
    '-y', '-f', 'image2pipe', '-framerate', String(FPS), '-i', 'pipe:0',
    // CRF 20 with a 2s GOP: past ~20 the only thing still being thrown away is
    // film grain, and CRF 17 spent 5x the bitrate to keep it (80 MB for 38s).
    '-c:v', 'libx264', '-preset', 'slow', '-crf', '20',
    '-pix_fmt', 'yuv420p', '-profile:v', 'high', '-level', '4.2',
    '-x264-params', 'keyint=60:min-keyint=30',
    '-movflags', '+faststart', dest,
  ], { stdio: ['pipe', 'ignore', 'pipe'] });
  let ffErr = '';
  ff.stderr.on('data', d => { ffErr += d; if (ffErr.length > 8000) ffErr = ffErr.slice(-8000); });
  const done = once(ff, 'close');

  process.stdout.write(`  ${fmtName} ${F.w}x${F.h} · ${frames} frames · ${DURATION}s\n`);
  for (let i = 0; i < frames; i++) {
    await page.evaluate((t) => window.seek(t), i / FPS);
    const png = await page.screenshot({ type: 'png' });
    if (!ff.stdin.write(png)) await once(ff.stdin, 'drain');
    if (i % 60 === 0 || i === frames - 1) {
      process.stdout.write(`\r  frame ${i + 1}/${frames}   `);
    }
  }
  process.stdout.write('\n');
  ff.stdin.end();
  const [code] = await done;
  if (code !== 0) throw new Error(`ffmpeg exited ${code}\n${ffErr}`);

  await page.evaluate((t) => window.seek(t), F.coverT);
  await page.screenshot({ path: path.join(OUT, F.cover), type: 'png' });
  await browser.close();

  const { size } = await fs.stat(dest);
  console.log(`  → ${F.file}  (${(size / 1e6).toFixed(1)} MB)`);
  console.log(`  → ${F.cover}`);
}

const argFmt = process.argv.includes('--format')
  ? process.argv[process.argv.indexOf('--format') + 1] : null;
const targets = argFmt ? [argFmt] : Object.keys(FORMATS);
for (const t of targets) {
  if (!FORMATS[t]) throw new Error(`unknown format '${t}' (wide|tall)`);
}

console.log('RP Forge launch trailer');
const fontCss = await ensureFonts();
for (const t of targets) await render(t, fontCss);
console.log('done.');
