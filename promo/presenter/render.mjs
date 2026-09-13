#!/usr/bin/env node
/**
 * Renders promo/presenter/scene.html to an MP4, frame by frame.
 *
 * Same deterministic contract as the other two renderers in promo/: seek(t)
 * derives the whole frame from t — including the embedded capture's position —
 * so a slow machine can't drop or duplicate a frame and the same commit always
 * produces the same video.
 *
 *   node promo/presenter/render.mjs                 # both formats
 *   node promo/presenter/render.mjs --format wide
 *   node promo/presenter/render.mjs --spot 2,9,17,24,30,36,43
 */
import { chromium } from 'playwright-core';
import ffmpegPath from 'ffmpeg-static';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import fs from 'node:fs/promises';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const CACHE = path.join(HERE, '..', 'launch', '.fonts-cache');   // shared with the launch trailer
const OUT = path.resolve(HERE, '..');
const CAPTURE = path.join(HERE, '..', 'showcase', 'nui-capture.mp4');

const FORMATS = {
  wide: { w: 1920, h: 1080, file: 'rpforge-what-it-does.mp4',
          cover: 'covers/what-it-does.png', coverT: 42.0 },
  tall: { w: 1080, h: 1920, file: 'shorts/rpforge-what-it-does-short.mp4',
          cover: 'covers/what-it-does-short.png', coverT: 42.0 },
};

const FONTS = [['Outfit', 400], ['Outfit', 600], ['Outfit', 700], ['Outfit', 800], ['Outfit', 900],
               ['Inter', 400], ['Inter', 500], ['Inter', 600], ['Inter', 700],
               ['JetBrains Mono', 400], ['JetBrains Mono', 500]];

async function fontCss() {
  await fs.mkdir(CACHE, { recursive: true });
  const faces = [];
  for (const [family, weight] of FONTS) {
    const slug = `${family.toLowerCase().replace(/\s+/g, '-')}-${weight}.ttf`;
    const dest = path.join(CACHE, slug);
    if (!(await fs.stat(dest).catch(() => null))) {
      const q = `https://fonts.googleapis.com/css2?family=${encodeURIComponent(family).replace(/%20/g, '+')}:wght@${weight}`;
      const css = await (await fetch(q, { headers: { 'User-Agent': 'Mozilla/5.0' } })).text();
      const url = css.match(/https:\/\/fonts\.gstatic\.com[^)]+/)?.[0];
      if (!url) throw new Error(`no font url for ${family} ${weight}`);
      await fs.writeFile(dest, Buffer.from(await (await fetch(url)).arrayBuffer()));
    }
    faces.push(`@font-face{font-family:'${family}';font-style:normal;font-weight:${weight};` +
               `src:url('/fonts/${slug}') format('truetype');}`);
  }
  return faces.join('\n');
}

/* Playwright's Chromium has no H.264 decoder, so the scene consumes a VP9 copy
   of the showcase capture. Derived and cached, never a second source of truth. */
async function ensureWebm() {
  const dst = path.join(HERE, 'nui.webm');
  const [a, b] = await Promise.all([fs.stat(CAPTURE), fs.stat(dst).catch(() => null)]);
  if (b && b.mtimeMs >= a.mtimeMs) return;
  console.log('  transcoding the showcase capture to VP9...');
  const ff = spawn(ffmpegPath, ['-y', '-i', CAPTURE, '-t', '10', '-c:v', 'libvpx-vp9',
    '-crf', '24', '-b:v', '0', '-speed', '4', '-row-mt', '1', '-tile-columns', '2',
    '-g', '5', '-keyint_min', '5', '-an', dst],
    { stdio: ['ignore', 'ignore', 'ignore'] });
  const [code] = await once(ff, 'close');
  if (code !== 0) throw new Error('vp9 transcode failed');
}

const TYPES = { '.html': 'text/html; charset=utf-8', '.json': 'application/json; charset=utf-8',
                '.mp4': 'video/mp4', '.webm': 'video/webm', '.png': 'image/png', '.ttf': 'font/ttf' };
function serve() {
  const server = http.createServer(async (req, res) => {
    const url = req.url.split('?')[0];
    const file = url.startsWith('/fonts/') ? path.join(CACHE, url.slice(7))
               : path.join(HERE, url === '/' ? 'scene.html' : url);
    let buf;
    try { buf = await fs.readFile(file); } catch { res.writeHead(404).end(); return; }
    const type = TYPES[path.extname(file)] || 'application/octet-stream';
    // Chromium will not seek a <video> unless the server answers range requests.
    const m = /bytes=(\d*)-(\d*)/.exec(req.headers.range || '');
    if (m) {
      const start = m[1] ? parseInt(m[1], 10) : 0;
      const end = m[2] ? parseInt(m[2], 10) : buf.length - 1;
      const chunk = buf.subarray(start, end + 1);
      res.writeHead(206, { 'Content-Type': type, 'Content-Length': chunk.length,
                           'Content-Range': `bytes ${start}-${end}/${buf.length}`,
                           'Accept-Ranges': 'bytes' });
      res.end(chunk);
      return;
    }
    res.writeHead(200, { 'Content-Type': type, 'Content-Length': buf.length, 'Accept-Ranges': 'bytes' });
    res.end(buf);
  });
  return new Promise(r => server.listen(0, '127.0.0.1', () => r(server)));
}

async function render(page, fmtName, frames, FPS) {
  const F = FORMATS[fmtName];
  const dest = path.join(OUT, F.file);
  await fs.mkdir(path.dirname(dest), { recursive: true });
  await fs.mkdir(path.dirname(path.join(OUT, F.cover)), { recursive: true });

  const ff = spawn(ffmpegPath, [
    '-y', '-f', 'image2pipe', '-framerate', String(FPS), '-i', 'pipe:0',
    '-c:v', 'libx264', '-preset', 'slow', '-crf', '20', '-pix_fmt', 'yuv420p',
    '-profile:v', 'high', '-level', '4.2', '-x264-params', 'keyint=60:min-keyint=30',
    '-movflags', '+faststart', dest,
  ], { stdio: ['pipe', 'ignore', 'ignore'] });
  const done = once(ff, 'close');

  console.log(`  ${fmtName} ${F.w}x${F.h} · ${frames} frames`);
  for (let i = 0; i < frames; i++) {
    await page.evaluate(t => window.seek(t), i / FPS);
    const png = await page.screenshot({ type: 'png' });
    if (!ff.stdin.write(png)) await once(ff.stdin, 'drain');
    if (i % 90 === 0 || i === frames - 1) process.stdout.write(`\r  frame ${i + 1}/${frames}   `);
  }
  process.stdout.write('\n');
  ff.stdin.end();
  const [code] = await done;
  if (code !== 0) throw new Error(`ffmpeg exited ${code}`);

  await page.evaluate(t => window.seek(t), F.coverT);
  await page.screenshot({ path: path.join(OUT, F.cover), type: 'png' });
  const { size } = await fs.stat(dest);
  console.log(`  → ${F.file}  (${(size / 1e6).toFixed(1)} MB)`);
  console.log(`  → ${F.cover}`);
}

const argFmt = process.argv.includes('--format') ? process.argv[process.argv.indexOf('--format') + 1] : null;
const spotArg = process.argv.includes('--spot') ? process.argv[process.argv.indexOf('--spot') + 1] : null;
const targets = argFmt ? [argFmt] : Object.keys(FORMATS);
for (const t of targets) if (!FORMATS[t]) throw new Error(`unknown format '${t}' (wide|tall)`);

console.log('RP Forge — what it does');
const css = await fontCss();
await ensureWebm();
const server = await serve();
const port = server.address().port;

const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH || '/opt/pw-browsers/chromium',
  args: ['--force-device-scale-factor=1', '--font-render-hinting=none',
         '--disable-lcd-text', '--hide-scrollbars', '--autoplay-policy=no-user-gesture-required'],
});

for (const fmtName of targets) {
  const F = FORMATS[fmtName];
  const page = await browser.newPage({ viewport: { width: F.w, height: F.h }, deviceScaleFactor: 1 });
  page.on('pageerror', e => console.error('[page]', e.message));
  await page.goto(`http://127.0.0.1:${port}/scene.html`, { waitUntil: 'load' });
  await page.addStyleTag({ content: css });
  await page.evaluate(f => { document.documentElement.dataset.format = f; }, fmtName);
  await page.evaluate(() => document.fonts.ready);
  await page.evaluate(() => window.__ready);
  await page.evaluate(() => window.dispatchEvent(new Event('resize')));

  const { DURATION, FPS } = await page.evaluate(() => window.__meta);

  if (spotArg) {
    const dir = '/tmp/claude-0/-home-user-rpforge/c7d1fbf5-910a-55a6-aa6e-ccdd7d54b03b/scratchpad/shots';
    await fs.mkdir(dir, { recursive: true });
    for (const t of spotArg.split(',').map(Number)) {
      await page.evaluate(v => window.seek(v), t);
      await page.screenshot({ path: `${dir}/pr-${fmtName}-${String(t).replace('.', '_')}.png` });
    }
    console.log(`  spot frames written (${fmtName})`);
  } else {
    await render(page, fmtName, Math.round(DURATION * FPS), FPS);
  }
  await page.close();
}

await browser.close();
server.close();
console.log('done.');
