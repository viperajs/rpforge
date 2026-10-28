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
 * в mp4-ката. Ако дефинира и window.VOICE (от voice.py), гласът се смесва
 * отгоре: ефектите и музиката се снишават, докато се говори (sidechain), и
 * целият микс се нормализира на −14 LUFS (нивото на TikTok/Reels/Shorts).
 * window.MIX = {bed, ratio, threshold, release} настройва смесването.
 *
 * Употреба:
 *   node frames.js <сцена.html> <изход.mp4>          пълното видео
 *   node frames.js <сцена.html> <изход.png> --still 1.2   един кадър (за преглед)
 *   ... --no-audio                                    без звук
 *   node frames.js <сцена.html> <изход.wav> --audio  само звука (за слушане/мерене)
 */
const { chromium } = require('playwright');
const { spawn, spawnSync } = require('child_process');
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
const noAudio = args.includes('--no-audio') && args.splice(args.indexOf('--no-audio'), 1);
const audioOnly = args.includes('--audio') && args.splice(args.indexOf('--audio'), 1);
const [scenePath, out] = args;
if (!scenePath || !out) {
  console.error('употреба: frames.js <сцена.html> <изход.mp4|png|wav> [--still <сек>] [--no-audio] [--audio]');
  process.exit(1);
}
if (!fs.existsSync(FF)) { console.error(`няма ffmpeg — пусни ${__dirname}/setup.sh`); process.exit(1); }

(async () => {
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
  const missing = await page.evaluate(() =>
    ['900 40px Outfit', '500 40px Inter', '400 40px "JetBrains Mono"'].filter(f => !document.fonts.check(f)));
  if (missing.length) console.warn('внимание: липсват шрифтове', missing, '— пусни setup.sh');

  if (still !== null) {
    await page.evaluate(t => window.render(t), Number(still));
    await page.screenshot({ path: out });
    await browser.close();
    console.log(`кадър: ${out} (t=${still}s)`);
    return;
  }

  const { fps, duration } = scene;
  const total = Math.round(duration * fps);
  const ffArgs = ['-y', '-hide_banner', '-loglevel', 'error',
    '-f', 'image2pipe', '-framerate', String(fps), '-i', '-'];
  let wav = null;
  const sfx = await page.evaluate(() => window.SFX || null);
  const voice = await page.evaluate(() => window.VOICE || null);
  const mix = await page.evaluate(() => window.MIX || {});
  if (audioOnly) {
    if (!sfx) { console.error('сцената няма window.SFX'); process.exit(1); }
    buildAudio(sfx, voice, mix, duration, scenePath, out);
    await browser.close();
    console.log(`звук: ${out}`);
    return;
  }
  if (sfx && !noAudio) {
    wav = out.replace(/\.mp4$/, '') + '.wav';
    buildAudio(sfx, voice, mix, duration, scenePath, wav);
    ffArgs.push('-i', wav, '-c:a', 'aac', '-b:a', '192k');
  }
  ffArgs.push('-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p',
    '-r', String(fps), '-movflags', '+faststart', '-shortest', out);
  const ff = spawn(FF, ffArgs, { stdio: ['pipe', 'inherit', 'inherit'] });
  const ffDone = new Promise((res, rej) => ff.on('close', c => (c ? rej(new Error('ffmpeg ' + c)) : res())));

  const t0 = Date.now();
  for (let i = 0; i < total; i++) {
    await page.evaluate(t => window.render(t), i / fps);
    const buf = await page.screenshot({ type: 'png' });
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

// Ефектите (sfx.js) + гласът, ако има → out (.wav).
function buildAudio(sfx, voice, mix, duration, scenePath, out) {
  if (!voice) { fs.writeFileSync(out, synth(sfx, duration)); return; }
  const vo = path.resolve(path.dirname(scenePath), voice.src);
  if (!fs.existsSync(vo)) {
    console.error(`няма го гласа ${vo} — пусни voice.py върху <сцена>.vo.json`); process.exit(1);
  }
  const bed = out + '.bed.wav';
  fs.writeFileSync(bed, synth(sfx, duration));
  // Гласът е моно 24 kHz; музиката под него се снишава, докато той звучи.
  const graph = `[1:a]aresample=44100,pan=stereo|c0=c0|c1=c0,apad=whole_dur=${duration},asplit=2[vo][key];` +
    `[0:a]volume=${mix.bed ?? 0.6}[b];` +
    `[b][key]sidechaincompress=threshold=${mix.threshold ?? 0.02}:ratio=${mix.ratio ?? 4}:attack=8:release=${mix.release ?? 350}[duck];` +
    `[duck][vo]amix=inputs=2:normalize=0:duration=first`;
  const loud = 'loudnorm=I=-14:TP=-1.5:LRA=11';
  // Два минавания: първото мери, второто прилага една линейна корекция
  // (еднопроходният loudnorm „помпа“ на къс клип).
  const ff = a => spawnSync(FF, ['-hide_banner', '-nostats', '-i', bed, '-i', vo, ...a], { encoding: 'utf8' });
  const p1 = ff(['-filter_complex', `${graph},${loud}:print_format=json`, '-f', 'null', '-']);
  const m = JSON.parse(p1.stderr.match(/\{[^{}]*"input_i"[^{}]*\}/)[0]);
  const p2 = ff(['-y', '-loglevel', 'error', '-filter_complex',
    `${graph},${loud}:measured_I=${m.input_i}:measured_TP=${m.input_tp}:measured_LRA=${m.input_lra}` +
    `:measured_thresh=${m.input_thresh}:offset=${m.target_offset}:linear=true,aresample=44100`,
    '-t', String(duration), out]);
  fs.unlinkSync(bed);
  if (p2.status) { console.error(p2.stderr); process.exit(1); }
}
