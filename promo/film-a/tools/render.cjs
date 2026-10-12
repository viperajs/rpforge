#!/usr/bin/env node
/**
 * Renders film.html frame by frame.
 *
 *   node tools/render.cjs                      full film -> out/rpforge-film-A.mp4 (needs out/audio.wav, see audio.py)
 *   node tools/render.cjs --stills 0,5.2,9.7   one PNG per time -> out/stills/
 *   node tools/render.cjs --beats              one PNG per beat (mid-beat) -> out/beats/
 *   node tools/render.cjs --cues               write out/cues.json (SFX cue list) and exit
 *   ... --from 4 --to 6                        render only part of the timeline (no audio)
 *
 * Each output frame is 4 subframes (t, t+1/240, ...) blended by ffmpeg tmix, at 60 fps.
 * The page is served over a tiny local HTTP server (fetch() can't read file://);
 * the footage is loaded as a blob URL, so no range requests are needed.
 */
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const http = require('http');
const path = require('path');
const fs = require('fs');

const ROOT = path.resolve(__dirname, '..');
const OUT = path.join(ROOT, 'out');
const args = process.argv.slice(2);
const opt = n => { const i = args.indexOf(n); return i < 0 ? null : (args[i + 1] && !args[i + 1].startsWith('--') ? args[i + 1] : true); };
const SUB = 4;
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png',
  '.mp4': 'video/mp4', '.woff2': 'font/woff2', '.wav': 'audio/wav', '.mp3': 'audio/mpeg' };

function serve() {
  return new Promise(res => {
    const srv = http.createServer((req, rsp) => {
      const p = path.join(ROOT, decodeURIComponent(req.url.split('?')[0]));
      if (!p.startsWith(ROOT) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { if (!req.url.includes('favicon')) console.error('404', req.url); rsp.writeHead(404); rsp.end(); return; }
      rsp.writeHead(200, { 'Content-Type': MIME[path.extname(p)] || 'application/octet-stream' });
      fs.createReadStream(p).pipe(rsp);
    });
    srv.listen(0, '127.0.0.1', () => res(srv));
  });
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const srv = await serve();
  const browser = await chromium.launch({ executablePath: '/opt/pw-browsers/chromium',
    args: ['--autoplay-policy=no-user-gesture-required', '--disable-gpu-vsync'] });
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  page.on('pageerror', e => { console.error('page error:', e.message); process.exit(1); });
  page.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') console.error('console:', m.text()); });
  await page.goto(`http://127.0.0.1:${srv.address().port}/film.html`);
  await page.waitForFunction(() => window.READY || window.FILM_ERROR, null, { timeout: 120000 });
  const err = await page.evaluate(() => window.FILM_ERROR);
  if (err) { console.error(err); process.exit(1); }
  const film = await page.evaluate(() => window.FILM);
  // Lossless PNG straight from CDP (optimizeForSpeed: ~3x faster than page.screenshot).
  const cdp = await page.context().newCDPSession(page);
  const grab = async () => Buffer.from((await cdp.send('Page.captureScreenshot', { format: 'png', optimizeForSpeed: true })).data, 'base64');
  const shoot = async (t, file) => { await page.evaluate(t => window.seek(t), t); await page.screenshot({ path: file }); };

  if (opt('--cues')) {
    fs.writeFileSync(path.join(OUT, 'cues.json'), JSON.stringify(film.cues, null, 1));
    console.log(`out/cues.json: ${film.cues.length} cues`);
  } else if (opt('--stills')) {
    const dir = path.join(OUT, 'stills'); fs.mkdirSync(dir, { recursive: true });
    for (const t of String(opt('--stills')).split(',').map(Number)) {
      const f = path.join(dir, `t${t.toFixed(3)}.png`); const t0 = Date.now(); await shoot(t, f);
      console.log(`${f}  (${Date.now() - t0} ms)`);
    }
  } else if (opt('--beats')) {
    const dir = path.join(OUT, 'beats'); fs.mkdirSync(dir, { recursive: true });
    for (let b = 1; b <= 30; b++) {
      const t = (b - 1) * 0.5 + 0.25;
      await shoot(t, path.join(dir, `beat${String(b).padStart(2, '0')}.png`));
    }
    console.log(`30 beat frames in ${dir}`);
  } else {
    const fps = film.fps, from = Number(opt('--from') || 0), to = Number(opt('--to') || film.duration);
    const n = Math.round((to - from) * fps);
    const partial = from > 0 || to < film.duration;
    const outFile = path.join(OUT, partial ? `part-${from}-${to}.mp4` : 'rpforge-film-A.mp4');
    const audio = path.join(OUT, 'audio.wav');
    const ff = ['-y', '-hide_banner', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(fps * SUB), '-i', '-'];
    if (!partial && fs.existsSync(audio)) ff.push('-i', audio);
    // Blend each group of 4 subframes into one frame (motion blur), keep 60 fps.
    ff.push('-vf', `tmix=frames=${SUB}:weights='1 1 1 1',select='eq(mod(n\\,${SUB})\\,${SUB - 1})',setpts=N/(${fps}*TB),format=yuv420p`,
      '-r', String(fps), '-c:v', 'libx264', '-preset', 'slow', '-crf', '16', '-profile:v', 'high', '-movflags', '+faststart');
    if (!partial && fs.existsSync(audio)) ff.push('-c:a', 'aac', '-b:a', '256k', '-shortest');
    ff.push(outFile);
    const proc = spawn('ffmpeg', ff, { stdio: ['pipe', 'inherit', 'inherit'] });
    const done = new Promise((res, rej) => proc.on('close', c => (c ? rej(new Error(`ffmpeg ${c}`)) : res())));
    const t0 = Date.now();
    for (let i = 0; i < n; i++) {
      for (let k = 0; k < SUB; k++) {
        // tmix averages subframes n-3..n and we keep n = 4i+3, so output frame i
        // is the shutter [t - 3/4 frame, t] at t = from + i/fps (t < 0 wraps to the loop's end).
        const t = from + (i + (k - (SUB - 1)) / SUB) / fps;
        await page.evaluate(t => window.seek(t), t);
        const buf = await grab();
        if (!proc.stdin.write(buf)) await new Promise(r => proc.stdin.once('drain', r));
      }
      if (i % 30 === 0) process.stdout.write(`\r${i}/${n} frames  ${((Date.now() - t0) / 1000).toFixed(0)} s`);
    }
    proc.stdin.end();
    await done;
    console.log(`\n${outFile}`);
  }
  await browser.close();
  srv.close();
})();
