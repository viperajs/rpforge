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
 * Употреба:
 *   node frames.js <сцена.html> <изход.mp4>          пълното видео
 *   node frames.js <сцена.html> <изход.png> --still 1.2   един кадър (за преглед)
 *   ... --no-audio                                    без звук
 *   ... --from <сек> --to <сек>                       само част от видеото
 *   ... --query "samples=2"                           параметри към сцената (?samples=2)
 *
 * WebGL сцените (scenes/flight.html) се зареждат асинхронно: ако сцената
 * дефинира window.sceneReady (Promise), чакаме го преди първия кадър.
 */
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');
const { synth } = require('./sfx');

const CHROME = ['/opt/pw-browsers/chromium-1194/chrome-linux/chrome',
                '/opt/pw-browsers/chromium/chrome-linux/chrome']
               .find(p => fs.existsSync(p));
const FF = path.join(__dirname, 'bin', 'ffmpeg');

const args = process.argv.slice(2);
const flag = n => { const i = args.indexOf(n); return i < 0 ? null : args.splice(i, 2)[1] ?? ''; };
const still = flag('--still');
const from = flag('--from'), to = flag('--to'), query = flag('--query');
const noAudio = args.includes('--no-audio') && args.splice(args.indexOf('--no-audio'), 1);
const [scenePath, out] = args;
if (!scenePath || !out) {
  console.error('употреба: frames.js <сцена.html> <изход.mp4|png> [--still <сек>] [--no-audio]');
  process.exit(1);
}
if (!fs.existsSync(FF)) { console.error(`няма ffmpeg — пусни ${__dirname}/setup.sh`); process.exit(1); }

(async () => {
  const browser = await chromium.launch({ ...(CHROME ? { executablePath: CHROME } : {}),
    // Сцената зарежда шрифтове и лого от съседни папки през file://.
    args: ['--allow-file-access-from-files'] });
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  page.on('pageerror', e => { console.error('грешка в сцената:', e.message); process.exit(1); });
  await page.goto('file://' + path.resolve(scenePath) + (query ? '?' + query : ''), { waitUntil: 'load' });
  await page.waitForFunction(() => window.SCENE, null, { timeout: 120000 });
  await page.evaluate(() => window.sceneReady);
  // Без изчакване на шрифтовете първите кадри излизат с резервния шрифт.
  // Шрифтовете се зареждат мързеливо — само когато нещо видимо ги ползва. Ако
  // първият кадър не ползва даден шрифт, document.fonts.ready не го чака и
  // по-късните кадри излизат с резервния. Затова зареждаме всички изрично.
  await page.evaluate(() => Promise.all([...document.fonts].map(f => f.load())));
  await page.evaluate(() => document.fonts.ready);
  const scene = await page.evaluate(() => window.SCENE);
  await page.setViewportSize({ width: scene.width, height: scene.height });
  const missing = await page.evaluate(() =>
    ['900 40px Outfit', '500 40px Inter', '400 40px "JetBrains Mono"'].filter(f => !document.fonts.check(f)));
  if (missing.length) console.warn('внимание: липсват шрифтове', missing, '— пусни setup.sh');

  if (still !== null) {
    await page.evaluate(t => window.render(t), Number(still));
    await page.screenshot({ path: out, timeout: 0 });
    await browser.close();
    console.log(`кадър: ${out} (t=${still}s)`);
    return;
  }

  const { fps } = scene;
  const first = from !== null ? Math.round(Number(from) * fps) : 0;
  const end = to !== null ? Math.round(Number(to) * fps) : Math.round(scene.duration * fps);
  const duration = (end - first) / fps;
  const total = end - first;
  const ffArgs = ['-y', '-hide_banner', '-loglevel', 'error',
    '-f', 'image2pipe', '-framerate', String(fps), '-i', '-'];
  let wav = null;
  const sfx = await page.evaluate(() => window.SFX || null);
  if (sfx && !noAudio && first === 0) {
    wav = out.replace(/\.mp4$/, '') + '.wav';
    fs.writeFileSync(wav, synth(sfx, duration));
    ffArgs.push('-i', wav, '-c:a', 'aac', '-b:a', '192k');
  }
  ffArgs.push('-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p',
    '-r', String(fps), '-movflags', '+faststart', '-shortest', out);
  const ff = spawn(FF, ffArgs, { stdio: ['pipe', 'inherit', 'inherit'] });
  const ffDone = new Promise((res, rej) => ff.on('close', c => (c ? rej(new Error('ffmpeg ' + c)) : res())));

  const t0 = Date.now();
  for (let i = 0; i < total; i++) {
    await page.evaluate(t => window.render(t), (first + i) / fps);
    const buf = await page.screenshot({ type: 'png', timeout: 0 });
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
    if (i % fps === 0) process.stdout.write(`\r${i}/${total} кадъра`);
  }
  ff.stdin.end();
  await ffDone;
  await browser.close();
  if (wav) fs.unlinkSync(wav);
  console.log(`\rготово: ${out}  ${scene.width}x${scene.height}  ${duration}s @ ${fps}fps  ` +
    `(${total} кадъра за ${((Date.now() - t0) / 1000).toFixed(0)}s, ${(fs.statSync(out).size / 1e6).toFixed(1)} MB)`);
})();
