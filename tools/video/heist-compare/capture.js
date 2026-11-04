#!/usr/bin/env node
/**
 * Captures the two NUIs frame by frame: each page runs on Playwright's paused
 * fake clock (Date, timers, rAF, performance), CSS animations are paused and
 * driven from the same virtual time, and every frame is a 2x screenshot. No
 * Lua runs; the pages get the messages their client scripts would send.
 *
 *   THEIRS_HTML=<their html/ dir> OURS_HTML=<heist/html dir> node capture.js [<clip> ...]
 *
 * Clips: theirs lockpick weld wire keypad board (default: all). Frames go to
 * footage/<clip>/, then each clip is encoded to public/footage/<clip>.mp4
 * (3840×2160 H.264) for the video. Extract each zip into its own folder first.
 */
const { chromium } = require('playwright');
const { execFileSync } = require('child_process');
const http = require('http');
const path = require('path');
const fs = require('fs');

const ROOT = __dirname;
const THEIRS = process.env.THEIRS_HTML && path.resolve(process.env.THEIRS_HTML);
const OURS = process.env.OURS_HTML && path.resolve(process.env.OURS_HTML);
if (!THEIRS || !OURS) { console.error('set THEIRS_HTML and OURS_HTML to the two html/ folders'); process.exit(1); }
const FFMPEG = process.env.FFMPEG || ['/usr/bin/ffmpeg', path.join(__dirname, '..', 'bin', 'ffmpeg')].find((p) => fs.existsSync(p)) || 'ffmpeg';
const FPS = 30, STEP = 1000 / FPS;
const BG = `radial-gradient(1400px 700px at 18% 112%, rgba(255,122,48,.20), transparent 62%),
  radial-gradient(1200px 800px at 88% -12%, rgba(78,64,210,.30), transparent 60%),
  radial-gradient(900px 500px at 55% 50%, rgba(25,200,255,.05), transparent 70%),
  linear-gradient(180deg, #0b0d1c 0%, #111427 55%, #08080f 100%)`;

function serve(dir) {
  const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css' };
  return new Promise(res => {
    const srv = http.createServer((req, rsp) => {
      const p = path.join(dir, decodeURIComponent(req.url.split('?')[0]));
      if (!p.startsWith(dir) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { rsp.writeHead(404); return rsp.end(); }
      rsp.writeHead(200, { 'content-type': types[path.extname(p)] || 'application/octet-stream' });
      fs.createReadStream(p).pipe(rsp);
    }).listen(0, '127.0.0.1', () => res(srv));
  });
}

// Lockpick: the virtual ms after the pin goes live at which the needle sits in the gate.
function pinCentre(pin) {
  let dt = pin.dir > 0 ? ((360 - pin.phase) % 360) * pin.period / 360 : (pin.phase % 360) * pin.period / 360;
  if (dt < 120) dt += pin.period;
  return dt;
}
// Weld: the first ms ≥ 250 at which the spark is in the middle of its band.
function weldPos(z, dt) { const x = ((z.phase / 1000 + dt / z.period) % 1 + 1) % 1; return (x < .5 ? x * 2 : 2 - 2 * x) * 100; }
function weldHit(z) {
  const mid = (z.lo + z.hi) / 2;
  for (let dt = 250; dt < 4000; dt += 1) if (Math.abs(weldPos(z, dt) - mid) < .6) return dt;
  throw new Error('no weld hit');
}
// A phase whose spark starts outside its band and crosses its middle between lo and hi ms.
function weldZone(period, lo, width, from, to) {
  for (let phase = 0; phase < 1000; phase += 7) {
    const z = { period, phase, lo, hi: lo + width }, p0 = weldPos(z, 0);
    if (p0 > z.lo - 10 && p0 < z.hi + 10) continue;
    const h = weldHit(z); if (h >= from && h <= to) return z;
  }
  throw new Error('no phase');
}

const ROWS = (r) => r.map(([id, name, grabbed, handed]) => ({ id, name, grabbed, handed, payout: handed * 4500 }));
const UPDATE = (stage, remaining, rows) => ({ action: 'update', data: {
  heistId: 7, stage, stageLabel: ['', 'Lockpick', 'Thermite Weld', 'Cash Grab', 'Drop-Off'][stage],
  stageDuration: [0, 150000, 120000, 180000, 600000][stage], remaining, selfId: 2, rows, spots: [2, 2, 2, 2], maxBags: 3 } });

const PREVIEW_PINS = [{ period: 1600, phase: 120, dir: 1 }, { period: 1450, phase: 200, dir: -1 }, { period: 1300, phase: 90, dir: 1 }, { period: 1150, phase: 260, dir: -1 }];

// Each clip: the page, its seconds, what happens at load, and timed actions (virtual ms from the start).
const CLIPS = {
  theirs: {
    dir: THEIRS, seconds: 7,
    async start(page) {
      await page.evaluate(() => window.postMessage({ action: 'startHeist', data: { duration: 30, targetScore: 100,
        sequence: ['W', 'A', 'S', 'D', 'Q', 'E', 'A', 'W'], scorePerHit: 5, penaltyPerMiss: -2 } }, '*'));
    },
    actions() {
      const seq = ['w', 'a', 's', 'd', 'q', 'e', 'a', 'w'], out = []; let t = 700, i = 0, n = 0;
      while (t < 6800) {
        // One wrong key early on, so the -2 shows too.
        if (n === 5) { out.push([t, 'press', 'd']); t += 300; n++; continue; }
        out.push([t, 'press', seq[i % 8]]); i++; n++; t += 255 + (n % 3) * 15;
      }
      return out;
    },
  },
  lockpick: {
    dir: OURS, seconds: 6.6, ours: true,
    async start(page) {
      await page.evaluate(m => window.postMessage(m, '*'), UPDATE(1, 128000, ROWS([[2, 'Mason Reyes', 0, 0], [5, 'Lena Kovac', 0, 0], [9, 'Tyrell Banks', 0, 0]])));
    },
    // The preview opened the lockpick at load with these pins; live 500 ms after, 450 ms after each set pin.
    actions(t0) {
      const out = []; let t = t0 + 500;
      for (const pin of PREVIEW_PINS) { t += pinCentre(pin); out.push([t, 'press', 'Space']); t += 450; }
      return out;
    },
  },
  weld: {
    dir: OURS, seconds: 5.2, ours: true,
    async start(page, clip) {
      await page.evaluate(m => window.postMessage(m, '*'), UPDATE(2, 96000, ROWS([[2, 'Mason Reyes', 0, 0], [5, 'Lena Kovac', 0, 0], [9, 'Tyrell Banks', 0, 0]])));
      clip.zones = [weldZone(1800, 62, 22, 420, 620), weldZone(1600, 28, 19, 380, 560), weldZone(1500, 56, 16, 380, 560),
        weldZone(1300, 22, 13, 340, 520), weldZone(1100, 70, 10, 300, 480)];
      await page.evaluate(z => window.postMessage({ action: 'openGame', mode: 'weld', id: 2, remaining: 30000, params: { zones: z, maxHeat: 3 } }, '*'), clip.zones);
    },
    actions(t0, clip) {
      const out = []; let t = t0 + 500;
      for (const z of clip.zones) { t += weldHit(z); out.push([t, 'press', 'Space']); t += 400; }
      return out;
    },
  },
  wire: {
    dir: OURS, seconds: 4.2, ours: true,
    async start(page) {
      await page.evaluate(m => window.postMessage(m, '*'), UPDATE(3, 132000, ROWS([[2, 'Mason Reyes', 2, 0], [5, 'Lena Kovac', 1, 0], [9, 'Tyrell Banks', 1, 0]])));
      await page.evaluate(() => window.postMessage({ action: 'openGame', mode: 'wirecut', id: 3, remaining: 10000,
        params: { wires: ['blue', 'red', 'green', 'yellow'], clue: 'Cut the wire directly right of RED.' } }, '*'));
    },
    actions(t0) { return [[t0 + 2600, 'press', '3']]; },
  },
  keypad: {
    dir: OURS, seconds: 6.4, ours: true,
    async start(page) {
      await page.evaluate(m => window.postMessage(m, '*'), UPDATE(4, 512000, ROWS([[5, 'Lena Kovac', 2, 2], [2, 'Mason Reyes', 3, 0], [9, 'Tyrell Banks', 2, 0]])));
      await page.evaluate(() => window.postMessage({ action: 'openGame', mode: 'keypad', id: 4, remaining: 15000, params: { showMs: 3000, code: '4827' } }, '*'));
    },
    // The code shows for 3 s, then it is typed; the server's broadcast after the handoff (3 bags × $4,500) lands on the board.
    actions(t0) {
      return [[t0 + 3350, 'press', '4'], [t0 + 3650, 'press', '8'], [t0 + 3950, 'press', '2'], [t0 + 4250, 'press', '7'],
        [t0 + 4900, 'post', UPDATE(4, 507000, ROWS([[2, 'Mason Reyes', 3, 3], [5, 'Lena Kovac', 2, 2], [9, 'Tyrell Banks', 2, 0]]))]];
    },
  },
  board: {
    dir: OURS, seconds: 5.5, ours: true,
    async start(page) {
      await page.keyboard.press('Escape');   // close the preview's lockpick: the scoreboard alone
      await page.evaluate(m => window.postMessage(m, '*'), UPDATE(4, 498000, ROWS([[5, 'Lena Kovac', 2, 2], [2, 'Mason Reyes', 3, 1], [9, 'Tyrell Banks', 2, 0]])));
    },
    actions(t0) {
      return [[t0 + 1500, 'post', UPDATE(4, 496500, ROWS([[2, 'Mason Reyes', 3, 3], [5, 'Lena Kovac', 2, 2], [9, 'Tyrell Banks', 2, 0]]))],
        [t0 + 3400, 'post', UPDATE(4, 494600, ROWS([[2, 'Mason Reyes', 3, 3], [5, 'Lena Kovac', 2, 2], [9, 'Tyrell Banks', 2, 2]]))]];
    },
  },
};

async function capture(name) {
  const clip = CLIPS[name];
  const srv = await serve(clip.dir), port = srv.address().port;
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 2 });
  page.on('pageerror', e => console.error(name, 'page error:', e.message));
  // NUI callbacks go to https://<resource>/…; answer them like the game would.
  await page.route(/^https:\/\/(rp-heist-minigame|heist)\//, r => r.fulfill({ status: 200, contentType: 'application/json', body: '{}',
    headers: { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*' } }));
  await page.clock.install({ time: new Date('2026-11-04T20:00:00Z') });
  await page.clock.pauseAt(new Date('2026-11-04T20:00:01Z'));
  await page.addInitScript(({ bg, ours }) => {
    // Our preview's demo ticker (3 s) is replaced by the messages each clip sends.
    if (ours) { const si = window.setInterval; window.setInterval = function (fn, ms, ...a) { return ms === 3000 ? 0 : si.call(this, fn, ms, ...a); }; }
    const css = `html, body, body.preview { background: ${bg} !important; background-attachment: fixed !important; }` +
      // The other page asks for 'Segoe UI' first, as in FiveM on Windows; this machine has none, so it gets Inter.
      `@font-face { font-family: 'Segoe UI'; src: local('Inter'); font-weight: 100 900; }`;
    document.addEventListener('DOMContentLoaded', () => { const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s); });
  }, { bg: BG, ours: !!clip.ours });
  await page.goto(`http://127.0.0.1:${port}/index.html`, { waitUntil: 'load' });
  await page.evaluate(() => document.fonts.ready);
  if (clip.ours) await page.waitForSelector('#mg-overlay:not(.hidden)');   // the preview's lockpick: the views are loaded
  const t0 = await page.evaluate(() => performance.now());
  await clip.start(page, clip);
  await page.waitForTimeout(300);   // the posted messages are delivered (real time; the page clock stays paused)
  const actions = clip.actions(t0, clip).sort((a, b) => a[0] - b[0]);

  const out = path.join(ROOT, 'footage', name);
  fs.rmSync(out, { recursive: true, force: true }); fs.mkdirSync(out, { recursive: true });
  const frames = Math.round(clip.seconds * FPS);
  let vnow = t0, ai = 0;
  const animate = () => page.evaluate(v => {
    for (const a of document.getAnimations()) {
      if (a.__born === undefined) { a.__born = v - (a.currentTime || 0); a.pause(); }
      a.currentTime = Math.max(0, v - a.__born);
    }
  }, vnow);
  for (let f = 0; f < frames; f++) {
    const target = t0 + f * STEP;
    while (ai < actions.length && actions[ai][0] <= target) {
      const [at, kind, arg] = actions[ai++];
      if (at > vnow) { await page.clock.runFor(at - vnow); vnow = at; await animate(); }
      if (kind === 'press') await page.keyboard.press(arg);
      else await page.evaluate(m => window.postMessage(m, '*'), arg);
    }
    if (target > vnow) { await page.clock.runFor(target - vnow); vnow = target; }
    await animate();
    await page.screenshot({ path: path.join(out, String(f + 1).padStart(5, '0') + '.png') });
  }
  await browser.close(); srv.close();
  fs.mkdirSync(path.join(ROOT, 'public', 'footage'), { recursive: true });
  execFileSync(FFMPEG, ['-y', '-hide_banner', '-loglevel', 'error', '-framerate', String(FPS), '-i', path.join(out, '%05d.png'),
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '12', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', path.join(ROOT, 'public', 'footage', `${name}.mp4`)]);
  console.log(`${name}: ${frames} frames, ${actions.length} actions → public/footage/${name}.mp4`);
}

(async () => {
  const names = process.argv.slice(2);
  for (const name of names.length ? names : Object.keys(CLIPS)) {
    if (!CLIPS[name]) throw new Error(`no clip "${name}"`);
    await capture(name);
  }
})().catch(e => { console.error(e); process.exit(1); });
