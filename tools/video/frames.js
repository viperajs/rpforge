#!/usr/bin/env node
/**
 * Рендерира анимирана сцена кадър по кадър и я кодира до mp4.
 *
 * Сцената е HTML файл, който дефинира window.SCENE = {width, height, duration, fps}
 * и window.render(t). За всеки кадър викаме render(t), правим screenshot и го
 * подаваме на ffmpeg през stdin. Нищо не тече в реално време, така че
 * резултатът е еднакъв при всяко пускане и не зависи от бързината на машината.
 *
 * Ако сцената дефинира window.SFX, sfx.js синтезира звук от него и той влиза
 * в mp4-ката.
 *
 * Motion blur: SCENE.subframes = N (по подразбиране 1) рендерира N под-кадъра
 * в рамките на SCENE.shutter (част от кадъра, по подразбиране 0.5 = 180°) и
 * ffmpeg ги осреднява в един. Вторият аргумент на render(t, tf) е времето на
 * самия кадър — сцената решава по него кой план се вижда, така че рязката
 * смяна на план не се размазва в двоен кадър.
 *
 * Кадрите се рендерират паралелно в няколко Chromium-а (--workers, по
 * подразбиране до 4); всеки кадър зависи само от t, значи редът не влияе.
 *
 * Употреба:
 *   node frames.js <сцена.html> <изход.mp4>          пълното видео
 *   node frames.js <сцена.html> <изход.png> --still 1.2   един кадър (за преглед)
 *   ... --no-audio                                    без звук
 *   ... --from 3.5 --to 6                             само част (без звук)
 *   ... --subframes 1 --workers 2                     замяна на настройките на сцената
 *   node frames.js "сцена.html#tall" изход.mp4        #… стига до сцената като location.hash
 */
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');
const os = require('os');
const { synth } = require('./sfx');

const CHROME = ['/opt/pw-browsers/chromium-1194/chrome-linux/chrome',
                '/opt/pw-browsers/chromium/chrome-linux/chrome']
               .find(p => fs.existsSync(p));
const FF = path.join(__dirname, 'bin', 'ffmpeg');

const args = process.argv.slice(2);
const flag = n => { const i = args.indexOf(n); return i < 0 ? null : args.splice(i, 2)[1] ?? ''; };
const still = flag('--still');
const from = flag('--from'), to = flag('--to');
const subOpt = flag('--subframes'), workOpt = flag('--workers');
const noAudio = args.includes('--no-audio') && args.splice(args.indexOf('--no-audio'), 1);
const [scenePath, out] = args;
if (!scenePath || !out) {
  console.error('употреба: frames.js <сцена.html> <изход.mp4|png> [--still <сек>] [--no-audio] ' +
    '[--from <сек> --to <сек>] [--subframes N] [--workers N]');
  process.exit(1);
}
if (!fs.existsSync(FF)) { console.error(`няма ffmpeg — пусни ${__dirname}/setup.sh`); process.exit(1); }

// Отваря сцената в нов Chromium и чака шрифтовете.
async function openScene() {
  const browser = await chromium.launch({ ...(CHROME ? { executablePath: CHROME } : {}),
    // Сцената зарежда шрифтове и лого от съседни папки през file://.
    args: ['--allow-file-access-from-files'] });
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  page.on('pageerror', e => { console.error('грешка в сцената:', e.message); process.exit(1); });
  await page.goto('file://' + path.resolve(scenePath), { waitUntil: 'load' });
  // Без изчакване на шрифтовете първите кадри излизат с резервния шрифт.
  // Шрифтовете се зареждат мързеливо — само когато нещо видимо ги ползва. Ако
  // първият кадър не ползва даден шрифт, document.fonts.ready не го чака и
  // по-късните кадри излизат с резервния. Затова зареждаме всички изрично.
  await page.evaluate(() => Promise.all([...document.fonts].map(f => f.load())));
  await page.evaluate(() => document.fonts.ready);
  const scene = await page.evaluate(() => window.SCENE);
  await page.setViewportSize({ width: scene.width, height: scene.height });
  return { browser, page, scene };
}

(async () => {
  const first = await openScene();
  const { page, scene } = first;
  const missing = await page.evaluate(() =>
    ['900 40px Outfit', '500 40px Inter', '400 40px "JetBrains Mono"'].filter(f => !document.fonts.check(f)));
  if (missing.length) console.warn('внимание: липсват шрифтове', missing, '— пусни setup.sh');

  if (still !== null) {
    await page.evaluate(t => window.render(t, t), Number(still));
    await page.screenshot({ path: out });
    await first.browser.close();
    console.log(`кадър: ${out} (t=${still}s)`);
    return;
  }

  const { fps, duration } = scene;
  const S = Math.max(1, Number(subOpt ?? scene.subframes ?? 1));
  const shutter = scene.shutter ?? .5;
  const f0 = from === null ? 0 : Math.round(Number(from) * fps);
  const f1 = to === null ? Math.round(duration * fps) : Math.round(Number(to) * fps);
  const total = f1 - f0, shots = total * S;
  const partial = from !== null || to !== null;

  const ffArgs = ['-y', '-hide_banner', '-loglevel', 'error',
    '-f', 'image2pipe', '-framerate', String(fps * S), '-i', '-'];
  let wav = null;
  const sfx = await page.evaluate(() => window.SFX || null);
  if (sfx && !noAudio && !partial) {
    wav = out.replace(/\.mp4$/, '') + '.wav';
    fs.writeFileSync(wav, synth(sfx, duration));
    ffArgs.push('-i', wav, '-c:a', 'aac', '-b:a', '192k');
  }
  // N под-кадъра → един: tmix осреднява последните N, select взима всеки N-ти.
  if (S > 1) ffArgs.push('-vf', `tmix=frames=${S},select='eq(mod(n\\,${S})\\,${S - 1})',setpts=N/${fps}/TB`);
  ffArgs.push('-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p',
    '-r', String(fps), '-movflags', '+faststart', '-shortest', out);
  const ff = spawn(FF, ffArgs, { stdio: ['pipe', 'inherit', 'inherit'] });
  const ffDone = new Promise((res, rej) => ff.on('close', c => (c ? rej(new Error('ffmpeg ' + c)) : res())));

  // Под-кадър k на кадър i: равномерно в затвора, центриран около кадъра.
  const timeOf = j => {
    const i = f0 + Math.floor(j / S), k = j % S;
    const off = S > 1 ? ((k + .5) / S - .5) * shutter : 0;
    return [(i + off) / fps, i / fps];
  };

  const W = Math.max(1, Math.min(shots, Number(workOpt ?? Math.min(4, os.cpus().length))));
  const pages = [first, ...await Promise.all(Array.from({ length: W - 1 }, openScene))];
  // Работниците взимат кадри през един; готовите чакат в `ready`, докато дойде
  // редът им за ffmpeg. Никой не бяга напред с повече от AHEAD кадъра.
  const ready = new Map(), AHEAD = W * 6;
  let written = 0, wake = null;
  const t0 = Date.now();
  const writer = (async () => {
    while (written < shots) {
      if (!ready.has(written)) { await new Promise(r => (wake = r)); continue; }
      const buf = ready.get(written); ready.delete(written);
      if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
      written++;
      if (written % (fps * S) === 0) process.stdout.write(`\r${written / S}/${total} кадъра`);
    }
  })();
  await Promise.all(pages.map(async ({ page: p }, w) => {
    for (let j = w; j < shots; j += W) {
      while (j - written > AHEAD) await new Promise(r => setTimeout(r, 5));
      await p.evaluate(([t, tf]) => window.render(t, tf), timeOf(j));
      ready.set(j, await p.screenshot({ type: 'png' }));
      if (wake) { const r = wake; wake = null; r(); }
    }
  }));
  await writer;
  ff.stdin.end();
  await ffDone;
  await Promise.all(pages.map(p => p.browser.close()));
  if (wav) fs.unlinkSync(wav);
  console.log(`\rготово: ${out}  ${scene.width}x${scene.height}  ${total / fps}s @ ${fps}fps` +
    `${S > 1 ? ` (${S} под-кадъра)` : ''}  ` +
    `(${total} кадъра за ${((Date.now() - t0) / 1000).toFixed(0)}s, ${(fs.statSync(out).size / 1e6).toFixed(1)} MB)`);
})();
