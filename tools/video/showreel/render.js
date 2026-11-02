#!/usr/bin/env node
/**
 * Renders an episode (index.html?ep=<name>, episodes/<name>.js) frame by frame.
 * Every command takes --ep <name> (default: showreel).
 *
 *   node render.js --still 3.2 [--still 7 ...] [--out dir]   preview PNGs
 *   node render.js --contact 0.5 [--out dir]                  one PNG every 0.5 s
 *   node render.js --video out.mp4 [--workers 4] [--audio data/<ep>/mix.wav] [--from s --to s]
 *   node render.js --events                                   the cue sheet for audio.py → data/<ep>/events.json
 *
 * The scene is served over a throwaway local HTTP server (WebGL refuses to
 * read images from file:// pages). Each worker is its own Chromium — WebGL
 * runs in SwiftShader, one GPU process per browser — rendering a contiguous
 * range of frames into a lossless segment; the segments are joined and
 * encoded once, with the soundtrack, at the end. Frames depend on t alone,
 * so the split never shows.
 */
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const http = require('http');
const path = require('path');
const fs = require('fs');
const os = require('os');

const ROOT = path.resolve(__dirname, '../../..');
const args = process.argv.slice(2);
const opt = (n, d) => { const i = args.indexOf(n); return i < 0 ? d : args[i + 1]; };
const all = n => args.flatMap((a, i) => (a === n ? [args[i + 1]] : []));
const EP = opt('--ep', 'showreel');
if (!/^[a-z]+$/.test(EP) || !fs.existsSync(path.join(__dirname, 'episodes', EP + '.js'))) {
  console.error(`no episode "${EP}" — see episodes/`); process.exit(1);
}
const FF = fs.existsSync('/usr/bin/ffmpeg') ? '/usr/bin/ffmpeg' : path.join(__dirname, '..', 'bin', 'ffmpeg');

const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png',
  '.woff2': 'font/woff2', '.json': 'application/json', '.wav': 'audio/wav' };
function serve() {
  return new Promise(res => {
    const srv = http.createServer((req, rsp) => {
      const p = path.join(ROOT, decodeURIComponent(req.url.split('?')[0]));
      if (!p.startsWith(ROOT) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { rsp.writeHead(404); return rsp.end(); }
      rsp.writeHead(200, { 'content-type': TYPES[path.extname(p)] || 'application/octet-stream' });
      fs.createReadStream(p).pipe(rsp);
    }).listen(0, '127.0.0.1', () => res(srv));
  });
}

async function openScene(port) {
  const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist',
    // Skia's CPU raster is ~3x faster here than its SwiftShader-backed one.
    '--disable-accelerated-2d-canvas'] });
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  page.on('pageerror', e => { console.error('scene error:', e.message); process.exit(1); });
  page.on('console', m => {
    // data/vo.js is optional (no voice-over yet → estimated timings), so its 404 is expected.
    if ((m.type() === 'error' || m.type() === 'warning') && !/404/.test(m.text())) console.error('scene:', m.text()); });
  page.on('requestfailed', () => {});
  await page.goto(`http://127.0.0.1:${port}/tools/video/showreel/index.html?ep=${EP}`, { waitUntil: 'load' });
  await page.evaluate(() => window.READY);
  const scene = await page.evaluate(() => window.SCENE);
  await page.setViewportSize({ width: scene.width, height: scene.height });   // a 9:16 episode is 1080×1920
  return { browser, page, scene };
}

async function still(port, times, outDir) {
  const { browser, page } = await openScene(port);
  fs.mkdirSync(outDir, { recursive: true });
  for (const t of times) {
    const t0 = Date.now();
    await page.evaluate(t => window.render(t), t);
    const f = path.join(outDir, `t${t.toFixed(2).padStart(5, '0')}.png`);
    await page.screenshot({ path: f });
    console.log(`${f}  (${Date.now() - t0} ms)`);
  }
  await browser.close();
}

async function worker(port, from, to, fps, seg, id) {
  const { browser, page } = await openScene(port);
  // Frames leave the page as JPEG (q .96) straight from the WebGL canvas —
  // ~50 ms against ~700 ms for a page screenshot — and are stored as-is
  // (MJPEG in MKV); the one real encode happens when the segments are joined.
  const ff = spawn(FF, ['-y', '-hide_banner', '-loglevel', 'error', '-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', String(fps), '-i', '-',
    '-c:v', 'copy', seg], { stdio: ['pipe', 'inherit', 'inherit'] });
  const done = new Promise((res, rej) => ff.on('close', c => (c ? rej(new Error('ffmpeg ' + c)) : res())));
  for (let i = from; i < to; i++) {
    const url = await page.evaluate(async t => { await window.render(t); return document.getElementById('out').toDataURL('image/jpeg', .96); }, i / fps);
    const buf = Buffer.from(url.slice(url.indexOf(',') + 1), 'base64');
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
    progress[id] = i - from + 1;
  }
  ff.stdin.end(); await done; await browser.close();
}
const progress = [];

async function video(port, out) {
  const probe = await openScene(port); const { fps, duration } = probe.scene; await probe.browser.close();
  const first = Math.round(Number(opt('--from', 0)) * fps);
  const last = Math.round(Number(opt('--to', duration)) * fps);
  const n = Math.max(1, Number(opt('--workers', Math.min(4, os.cpus().length))));
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'showreel-'));
  const per = Math.ceil((last - first) / n), jobs = [], segs = [];
  const t0 = Date.now();
  for (let k = 0; k < n; k++) {
    const a = first + k * per, b = Math.min(last, a + per); if (a >= b) break;
    const seg = path.join(tmp, `seg${k}.mkv`); segs.push(seg); progress[k] = 0;
    jobs.push(worker(port, a, b, fps, seg, k));
  }
  const tick = setInterval(() => {
    const d = progress.reduce((s, v) => s + v, 0), el = (Date.now() - t0) / 1000;
    process.stdout.write(`\r${d}/${last - first} frames  ${el.toFixed(0)}s  eta ${d ? ((last - first - d) * el / d).toFixed(0) : '?'}s   `);
  }, 2000);
  await Promise.all(jobs); clearInterval(tick);
  fs.writeFileSync(path.join(tmp, 'list.txt'), segs.map(s => `file '${s}'`).join('\n'));
  const audio = opt('--audio', null);
  const ffArgs = ['-y', '-hide_banner', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', path.join(tmp, 'list.txt')];
  if (audio) ffArgs.push('-i', audio);
  ffArgs.push('-map', '0:v');
  if (audio) ffArgs.push('-map', '1:a', '-c:a', 'aac', '-b:a', '256k', '-ar', '48000');
  ffArgs.push('-c:v', 'libx264', '-preset', 'slow', '-crf', opt('--crf', '19'), '-tune', 'film', '-profile:v', 'high',
    // aq-mode 3 spends bits on the dark gradients, where banding would show first.
    '-x264-params', 'aq-mode=3:aq-strength=0.9',
    '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
    // JPEG frames are full-range BT.601; the delivery file is limited-range BT.709.
    '-vf', 'scale=in_color_matrix=bt601:in_range=pc:out_color_matrix=bt709:out_range=tv', '-r', String(fps), '-movflags', '+faststart', '-shortest', out);
  await new Promise((res, rej) => spawn(FF, ffArgs, { stdio: 'inherit' }).on('close', c => (c ? rej(new Error('ffmpeg ' + c)) : res())));
  if (!args.includes('--keep')) fs.rmSync(tmp, { recursive: true, force: true });
  console.log(`\ndone: ${out}  (${last - first} frames in ${((Date.now() - t0) / 1000).toFixed(0)}s, ${(fs.statSync(out).size / 1e6).toFixed(1)} MB)`);
}

(async () => {
  const srv = await serve(); const port = srv.address().port;
  try {
    const outDir = opt('--out', path.join(__dirname, 'preview'));
    if (all('--still').length) await still(port, all('--still').map(Number), outDir);
    else if (opt('--contact', null)) {
      const probe = await openScene(port); const { duration } = probe.scene; await probe.browser.close();
      const step = Number(opt('--contact')); const ts = []; for (let t = 0; t < duration; t += step) ts.push(+t.toFixed(3));
      await still(port, ts, outDir);
    } else if (args.includes('--events')) {
      // The cue sheet for audio.py: every sound event on the picture's clock,
      // and where the score's drums come in and its final hit lands.
      const { browser, page, scene } = await openScene(port);
      const ev = await page.evaluate(() => ({ events: window.SFX_EVENTS, music: Shots.music, Q: Shots.Q, T: Shots.T, vo: !!window.VO }));
      await browser.close();
      const out = path.join(__dirname, 'data', EP, 'events.json');
      fs.mkdirSync(path.dirname(out), { recursive: true });
      fs.writeFileSync(out, JSON.stringify({ ...ev, duration: scene.duration }, null, 1));
      console.log(`events: ${path.relative(process.cwd(), out)} (${ev.events.length} cues, voice-over timings: ${ev.vo ? 'real' : 'estimated'})`);
    } else if (opt('--video', null)) await video(port, opt('--video'));
    else console.error('usage: render.js [--ep <name>] --still <t> | --contact <step> | --video <out.mp4> | --events');
  } finally { srv.close(); }
})();
