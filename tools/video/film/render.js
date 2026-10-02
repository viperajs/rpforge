#!/usr/bin/env node
/**
 * Рендерира филм (film.html или short.html) кадър по кадър → H.264 mp4 (+ синтезиран звук).
 *
 * За всеки кадър i: seek(i / fps) в страницата, после снимка през CDP, после
 * JPEG-ът отива направо в stdin на ffmpeg. Нищо не зависи от реалното време,
 * затова резултатът е гладък при всякаква скорост на рендера и се повтаря
 * бит по бит.
 *
 *   node film/render.js [--film film|short] [--out file.mp4] [--fps 60] [--from s] [--to s]
 *                       [--workers 3] [--silent] [--stills 1.2,14,30 --dir out/]
 *
 * --film     кой филм: film (по подразбиране, 16:9) или short (15 s, 9:16)
 * --stills   само PNG-та на дадените секунди (бърз преглед, без видео)
 * --silent   без звук (иначе score.js синтезира саундтрак по сигналите на сцените,
 *            а гласът от FILM.voice се наслагва отгоре с музиката свита под него)
 * --workers  паралелни Chromium-и, всеки рендерира свой отрязък
 * --cues f   само записва сигналите за звука (за score.js) и спира
 */
const { chromium } = require('playwright');
const { spawn, spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const DIR = __dirname;
const FF = path.join(DIR, '..', 'bin', 'ffmpeg');
const CHROME = ['/opt/pw-browsers/chromium-1194/chrome-linux/chrome',
                '/opt/pw-browsers/chromium/chrome-linux/chrome']
               .find(p => fs.existsSync(p));

function args() {
  const a = process.argv.slice(2), o = {};
  for (let i = 0; i < a.length; i++) {
    if (!a[i].startsWith('--')) continue;
    const k = a[i].slice(2), v = a[i + 1] && !a[i + 1].startsWith('--') ? a[++i] : true;
    o[k] = v;
  }
  return o;
}
const A = args();
const FPS = +(A.fps || 60);
const FILM = String(A.film || 'film');
const ROOT = path.join(DIR, '..', '..', '..');
// изходът по подразбиране се декларира от самия филм (FILM.out, спрямо корена на репото)
const outPath = meta => path.resolve(A.out || path.join(ROOT, meta.out));

async function openFilm() {
  const browser = await chromium.launch({
    ...(CHROME ? { executablePath: CHROME } : {}),
    args: ['--allow-file-access-from-files', '--disable-lcd-text', '--font-render-hinting=none'],
  });
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  page.on('pageerror', e => { console.error('грешка в страницата:', e.message); process.exit(1); });
  page.on('console', m => { if (m.type() === 'error') console.error('console:', m.text()); });
  const ready = () => page.waitForFunction(() => window.FILM && window.FILM.ready === true, null, { timeout: 60000 });
  await page.goto('file://' + path.join(DIR, FILM + '.html'));
  await ready();
  // вертикалният филм иска вертикален прозорец — и презареждане, за да се замери наново
  const [w, h] = await page.evaluate(() => [window.FILM.W, window.FILM.H]);
  if (w !== 1920 || h !== 1080) {
    await page.setViewportSize({ width: w, height: h });
    await page.reload();
    await ready();
  }
  const cdp = await page.context().newCDPSession(page);
  return { browser, page, cdp };
}

async function shot(cdp, format) {
  const { data } = await cdp.send('Page.captureScreenshot', {
    format, ...(format === 'jpeg' ? { quality: 95 } : {}), optimizeForSpeed: format === 'png',
  });
  return Buffer.from(data, 'base64');
}

async function stills() {
  const dir = path.resolve(A.dir || '.');
  fs.mkdirSync(dir, { recursive: true });
  const { browser, page, cdp } = await openFilm();
  for (const s of String(A.stills).split(',').map(Number)) {
    await page.evaluate(t => window.seek(t), s);
    const f = path.join(dir, `still-${s.toFixed(2).padStart(6, '0')}.png`);
    fs.writeFileSync(f, await shot(cdp, 'png'));
    console.log(f);
  }
  await browser.close();
}

/** Един работник: кадри [f0, f1) → собствен mp4 отрязък. */
async function worker(id, f0, f1, file, progress) {
  const { browser, page, cdp } = await openFilm();
  const ff = spawn(FF, ['-y', '-hide_banner', '-loglevel', 'error',
    '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'mjpeg', '-i', '-',
    '-c:v', 'libx264', '-preset', 'slow', '-crf', String(A.crf || 18), '-tune', 'animation',
    '-pix_fmt', 'yuv420p', '-r', String(FPS), file], { stdio: ['pipe', 'inherit', 'inherit'] });
  const done = new Promise((res, rej) => ff.on('close', c => (c === 0 ? res() : rej(new Error('ffmpeg ' + c)))));
  for (let f = f0; f < f1; f++) {
    await page.evaluate(t => window.seek(t), f / FPS);
    const buf = await shot(cdp, 'jpeg');
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
    progress[id] = f - f0 + 1;
  }
  ff.stdin.end();
  await done;
  await browser.close();
}

async function film() {
  // продължителността и сигналите идват от самия филм
  const probe = await openFilm();
  const meta = await probe.page.evaluate(() => ({ duration: window.FILM.duration, cues: window.FILM.cues, music: window.FILM.music, out: window.FILM.out, voice: window.FILM.voice || [] }));
  await probe.browser.close();
  const OUT = outPath(meta);

  const from = +(A.from || 0), to = Math.min(+(A.to || meta.duration), meta.duration);
  const F0 = Math.round(from * FPS), F1 = Math.round(to * FPS), N = F1 - F0;
  const workers = Math.max(1, Math.min(+(A.workers || 3), 8));
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'rpf-film-'));
  console.log(`рендер: ${N} кадъра (${from}s → ${to}s) @ ${FPS}fps, ${workers} работника`);

  const progress = new Array(workers).fill(0), parts = [];
  const t0 = Date.now();
  const tick = setInterval(() => {
    const d = progress.reduce((a, b) => a + b, 0), el = (Date.now() - t0) / 1000;
    const rate = d / el, eta = rate ? (N - d) / rate : 0;
    process.stdout.write(`\r  ${d}/${N} кадъра  ${rate.toFixed(1)} к/с  остават ~${Math.ceil(eta)}s   `);
  }, 1000);

  const jobs = [];
  for (let w = 0; w < workers; w++) {
    const a = F0 + Math.floor((N * w) / workers), b = F0 + Math.floor((N * (w + 1)) / workers);
    const file = path.join(tmp, `part${w}.mp4`);
    parts.push(file);
    jobs.push(worker(w, a, b, file, progress));
  }
  await Promise.all(jobs);
  clearInterval(tick);
  console.log(`\n  кадрите готови за ${((Date.now() - t0) / 1000).toFixed(0)}s`);

  const list = path.join(tmp, 'list.txt');
  fs.writeFileSync(list, parts.map(p => `file '${p}'`).join('\n'));
  const video = path.join(tmp, 'video.mp4');
  run(['-y', '-f', 'concat', '-safe', '0', '-i', list, '-c', 'copy', video]);

  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  if (A.silent) {
    run(['-y', '-i', video, '-c', 'copy', '-movflags', '+faststart', OUT]);
  } else {
    const cues = path.join(tmp, 'cues.json'), wav = path.join(tmp, 'score.wav');
    fs.writeFileSync(cues, JSON.stringify({ duration: meta.duration, cues: meta.cues, music: meta.music }));
    const s = spawnSync('node', [path.join(DIR, 'score.js'), cues, wav, String(from), String(to)], { stdio: 'inherit' });
    if (s.status !== 0) throw new Error('score.js се провали');
    if (meta.voice.length) {
      // глас: всеки ред на своето място (спрямо --from), музиката се свива под него
      const ins = ['-i', video, '-i', wav], parts = [];
      meta.voice.forEach((v, i) => {
        ins.push('-i', path.join(ROOT, v.src));
        const d = v.at - from;
        parts.push(d >= 0 ? `[${i + 2}]adelay=${Math.round(d * 1000)}:all=1[v${i}]`
                          : `[${i + 2}]atrim=start=${(-d).toFixed(3)},asetpts=PTS-STARTPTS[v${i}]`);
      });
      const fc = parts.join(';') + ';' +
        meta.voice.map((_, i) => `[v${i}]`).join('') +
        `amix=inputs=${meta.voice.length}:normalize=0:dropout_transition=0,aformat=channel_layouts=stereo,` +
        // до пълната дължина — иначе компресорът спира с последния ред и клипът се скъсява
        `apad=whole_dur=${(to - from).toFixed(3)},asplit=2[vo][vk];` +
        `[1]volume=0.5[m];[m][vk]sidechaincompress=threshold=0.02:ratio=6:attack=20:release=450[duck];` +
        `[duck][vo]amix=inputs=2:normalize=0:duration=first,loudnorm=I=-14:TP=-1.5:LRA=9[a]`;
      run(['-y', ...ins, '-filter_complex', fc, '-map', '0:v', '-map', '[a]', '-c:v', 'copy',
        '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-shortest', '-movflags', '+faststart', OUT]);
    } else {
      // -14 LUFS е нивото, до което YouTube нормализира така или иначе
      run(['-y', '-i', video, '-i', wav, '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
        '-af', 'loudnorm=I=-14:TP=-1.5:LRA=9', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000',
        '-shortest', '-movflags', '+faststart', OUT]);
    }
  }
  fs.rmSync(tmp, { recursive: true, force: true });
  const mb = (fs.statSync(OUT).size / 1048576).toFixed(1);
  console.log(`готово: ${OUT}  (${mb} MB, ${(to - from).toFixed(1)}s)`);
}

function run(a) {
  const r = spawnSync(FF, ['-hide_banner', '-loglevel', 'error', ...a], { stdio: 'inherit' });
  if (r.status !== 0) throw new Error('ffmpeg: ' + a.join(' '));
}

async function dumpCues() {
  const { browser, page } = await openFilm();
  const meta = await page.evaluate(() => ({ duration: window.FILM.duration, cues: window.FILM.cues, music: window.FILM.music }));
  await browser.close();
  fs.writeFileSync(path.resolve(A.cues), JSON.stringify(meta));
  console.log(`сигнали: ${A.cues} (${meta.cues.length})`);
}

(A.cues ? dumpCues() : A.stills ? stills() : film()).catch(e => { console.error(e); process.exit(1); });
