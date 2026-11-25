#!/usr/bin/env node
/**
 * Renders a scene (see frames.js: window.SCENE + window.render(t)) frame by
 * frame into a looping GIF, for places that take no video: a Discord banner.
 *
 * The scene's last frame must lead into its first — render(duration) is never
 * drawn, render(0) follows the last one.
 *
 * Usage:
 *   node gif.js <scene.html[?query]> <out.gif>            the loop
 *   node gif.js <scene.html[?query]> <out.png> --still 1.2   one frame
 *   ... --fps 15        fewer frames than the scene asks for (a smaller file)
 *   ... --colors 128    a smaller palette (a smaller file)
 */
const { chromium } = require('playwright');
const { spawnSync } = require('child_process');
const path = require('path');
const fs = require('fs');
const os = require('os');

const OWN_FF = path.join(__dirname, 'bin', 'ffmpeg');
const FF = fs.existsSync(OWN_FF) ? OWN_FF : 'ffmpeg';

const args = process.argv.slice(2);
const flag = n => { const i = args.indexOf(n); return i < 0 ? null : args.splice(i, 2)[1] ?? ''; };
const still = flag('--still'), fpsArg = flag('--fps'), colors = Number(flag('--colors') || 256);
const [scene, out] = args;
if (!scene || !out) {
  console.error('usage: gif.js <scene.html[?query]> <out.gif|png> [--still <s>] [--fps <n>] [--colors <n>]');
  process.exit(1);
}

(async () => {
  const [file, query] = scene.split('?');
  const browser = await chromium.launch({ args: ['--allow-file-access-from-files'] });
  const page = await browser.newPage({ viewport: { width: 960, height: 540 }, deviceScaleFactor: 1 });
  page.on('pageerror', e => { console.error('scene error:', e.message); process.exit(1); });
  await page.goto('file://' + path.resolve(file) + (query ? '?' + query : ''), { waitUntil: 'load' });
  // Fonts load lazily; without this the first frames come out in the fallback.
  await page.evaluate(() => Promise.all([...document.fonts].map(f => f.load())));
  await page.evaluate(() => document.fonts.ready);
  const s = await page.evaluate(() => window.SCENE);
  await page.setViewportSize({ width: s.width, height: s.height });

  if (still !== null) {
    await page.evaluate(t => window.render(t), Number(still));
    await page.screenshot({ path: out });
    await browser.close();
    return;
  }

  const fps = Number(fpsArg || s.fps), n = Math.round(s.duration * fps);
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'gif-'));
  for (let i = 0; i < n; i++) {
    await page.evaluate(t => window.render(t), i / fps);
    await page.screenshot({ path: path.join(dir, `f${String(i).padStart(4, '0')}.png`) });
  }
  await browser.close();

  // One palette for the whole loop, then every frame mapped onto it; only the
  // rectangle that changed is stored per frame.
  const filter = `split[a][b];[a]palettegen=max_colors=${colors}:stats_mode=full[p];` +
                 '[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle';
  const r = spawnSync(FF, ['-y', '-loglevel', 'error', '-framerate', String(fps), '-i', path.join(dir, 'f%04d.png'),
                           '-filter_complex', filter, '-loop', '0', out], { stdio: 'inherit' });
  fs.rmSync(dir, { recursive: true, force: true });
  if (r.status !== 0) process.exit(r.status || 1);
  console.log(`${out}: ${n} frames, ${s.width}x${s.height}, ${(fs.statSync(out).size / 1e6).toFixed(2)} MB`);
})();
