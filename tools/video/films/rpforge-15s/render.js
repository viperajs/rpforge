#!/usr/bin/env node
/**
 * Renders scene.html frame by frame and encodes it with ffmpeg (no audio —
 * build.sh muxes the mix in afterwards).
 *
 *   node render.js wide out/wide.mp4               the whole film
 *   node render.js tall out/tall.mp4 --range 0:240 a test window
 *   node render.js wide qa/still.png --still 30     one frame (frame number)
 */
const path = require('path');
const fs = require('fs');
const { spawn } = require('child_process');
const { chromium } = require(path.join(__dirname, '../../node_modules/playwright'));

const args = process.argv.slice(2);
const opt = n => { const i = args.indexOf(n); return i < 0 ? null : args.splice(i, 2)[1]; };
const still = opt('--still'), range = opt('--range');
const [fmt, out] = args;
const CHROME = ['/opt/pw-browsers/chromium-1194/chrome-linux/chrome', '/opt/pw-browsers/chromium/chrome-linux/chrome'].find(p => fs.existsSync(p));

(async () => {
  const browser = await chromium.launch({ executablePath: CHROME, args: ['--allow-file-access-from-files', '--force-color-profile=srgb'] });
  const page = await browser.newPage({ viewport: fmt === 'tall' ? { width: 1080, height: 1920 } : { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  page.on('pageerror', e => { console.error('scene error:', e.message); process.exit(1); });
  page.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') console.error('console:', m.text()); });
  await page.goto('file://' + path.join(__dirname, 'scene.html') + '?fmt=' + fmt);
  await page.evaluate(() => Promise.all([...document.fonts].map(f => f.load())));
  await page.waitForFunction(() => window.READY === true);
  await page.evaluate(() => window.setupScene());
  const missing = await page.evaluate(() => ['900 40px Outfit', '500 40px Inter', '400 40px "JetBrains Mono"'].filter(f => !document.fonts.check(f)));
  if (missing.length) { console.error('missing fonts', missing); process.exit(1); }
  const S = await page.evaluate(() => window.SCENE);
  if (still !== null) {
    for (const s of still.split(',')) {
      await page.evaluate(f => window.render(f / 60), Number(s));
      const o = still.includes(',') ? out.replace(/\.png$/, `-${s}.png`) : out;
      await page.screenshot({ path: o });
    }
    await browser.close(); console.log('still:', out); return;
  }
  const [a, b] = range ? range.split(':').map(Number) : [0, S.frames];
  const ff = spawn('ffmpeg', ['-y', '-hide_banner', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(S.fps), '-i', '-',
    '-c:v', 'libx264', '-preset', 'slow', '-crf', '16', '-pix_fmt', 'yuv420p', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709',
    '-r', String(S.fps), '-movflags', '+faststart', out], { stdio: ['pipe', 'inherit', 'inherit'] });
  const done = new Promise((res, rej) => ff.on('close', c => (c ? rej(new Error('ffmpeg ' + c)) : res())));
  const t0 = Date.now();
  for (let i = a; i < b; i++) {
    await page.evaluate(f => window.render(f / 60), i);
    const buf = await page.screenshot({ type: 'png' });
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
    if (i % 60 === 0) process.stdout.write(`\r${fmt} ${i}/${b}`);
  }
  ff.stdin.end(); await done; await browser.close();
  console.log(`\r${fmt}: ${out} frames ${a}-${b} in ${((Date.now() - t0) / 1000).toFixed(0)}s`);
})();
