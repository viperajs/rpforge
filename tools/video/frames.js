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
 * Ако сцената дефинира window.VOICE, voice.py чете редовете с Kokoro (локално)
 * и ги слага на времето им. Времената на думите се връщат в сцената като
 * window.VOICE_TIMING (за надписите) още преди първия кадр. Музиката и
 * ефектите се свалят под гласа (sidechain), а сборът се нормализира до
 * -14 LUFS — нивото, до което YouTube сваля всичко по-силно. Ред, който не
 * се побира до следващия, спира рендера.
 *
 * Употреба:
 *   node frames.js <сцена.html> <изход.mp4>          пълното видео
 *   node frames.js <сцена.html> <изход.png> --still 1.2   един кадър (за преглед)
 *   ... --no-audio                                    без звук
 *   node frames.js <сцена.html> <изход.m4a> --audio-only  само звука (бърза проверка)
 */
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');
const { spawnSync } = require('child_process');
const { synth } = require('./sfx');

const CHROME = ['/opt/pw-browsers/chromium-1194/chrome-linux/chrome',
                '/opt/pw-browsers/chromium/chrome-linux/chrome']
               .find(p => fs.existsSync(p));
const FF = path.join(__dirname, 'bin', 'ffmpeg');

const args = process.argv.slice(2);
const flag = n => { const i = args.indexOf(n); return i < 0 ? null : args.splice(i, 2)[1] ?? ''; };
const still = flag('--still');
const noAudio = args.includes('--no-audio') && args.splice(args.indexOf('--no-audio'), 1);
const audioOnly = args.includes('--audio-only') && args.splice(args.indexOf('--audio-only'), 1);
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

  // Гласът се синтезира преди кадрите: надписите в сцената зависят от
  // времената на думите. voice.py кешира всеки ред, така че --still е бърз.
  const voice = await page.evaluate(() => window.VOICE || null);
  const base = out.replace(/\.(mp4|png|m4a|wav)$/, '');
  let voiceWav = null;
  if (voice) {
    voiceWav = base + '.voice.wav';
    const r = spawnSync('python3', [path.join(__dirname, 'voice.py'), voiceWav], {
      input: JSON.stringify({ duration: scene.duration, ...voice }), encoding: 'utf8', maxBuffer: 64 << 20 });
    if (r.stderr) process.stderr.write(r.stderr);
    if (r.status !== 0) {
      console.error(r.status === 2 ? 'гласът не се побира — оправи времената в window.VOICE' : 'voice.py гръмна');
      process.exit(1);
    }
    const timing = JSON.parse(r.stdout);
    await page.evaluate(v => { window.VOICE_TIMING = v; }, timing);
    console.log(`глас: ${timing.voice}, ${timing.lines.length} реда, ` +
      `${timing.lines.reduce((s, l) => s + l.dur, 0).toFixed(1)}s реч от ${scene.duration}s`);
  }

  const cleanup = () => { for (const f of [wav, voiceWav]) if (f && fs.existsSync(f)) fs.unlinkSync(f); };
  let wav = null;

  if (still !== null) {
    await page.evaluate(t => window.render(t), Number(still));
    await page.screenshot({ path: out });
    await browser.close();
    cleanup();
    console.log(`кадър: ${out} (t=${still}s)`);
    return;
  }

  const { fps, duration } = scene;
  const total = Math.round(duration * fps);
  const sfx = await page.evaluate(() => window.SFX || null);
  if (sfx && !noAudio) {
    wav = base + '.sfx.wav';
    fs.writeFileSync(wav, synth(sfx, duration));
  }
  // Звукът: входовете след видеото (ако има такова) и как се смесват.
  const aIn = [], aArgs = [];
  if (!noAudio && voiceWav) {
    // Вход 0 е тръбата с кадрите, освен при --audio-only.
    const off = audioOnly ? 0 : 1, at = () => off + aIn.length / 2;
    const s = wav ? at() : null;
    if (wav) aIn.push('-i', wav);
    const v = at();
    aIn.push('-i', voiceWav);
    // Гласът става стерео и управлява компресора на фона: музиката пада, щом
    // някой говори, и се връща плавно (release) в паузите.
    const graph = wav
      ? `[${v}:a]aresample=44100,pan=stereo|c0=c0|c1=c0,asplit=2[vo][key];` +
        `[${s}:a]volume=${voice.bed ?? 0.5}[bed0];` +
        `[bed0][key]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=350[bed];` +
        `[bed][vo]amix=inputs=2:normalize=0:duration=longest,`
      : `[${v}:a]aresample=44100,pan=stereo|c0=c0|c1=c0,`;
    if (!audioOnly) aArgs.push('-map', '0:v');
    aArgs.push('-filter_complex', graph + 'loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100[a]', '-map', '[a]');
  } else if (wav) {
    aIn.push('-i', wav);
  }
  if (aIn.length) aArgs.push('-c:a', 'aac', '-b:a', '192k');

  if (audioOnly) {
    if (!aIn.length) { console.error('сцената няма звук'); process.exit(1); }
    const r = spawnSync(FF, ['-y', '-hide_banner', '-loglevel', 'error', ...aIn, ...aArgs, '-t', String(duration), out],
      { stdio: 'inherit' });
    await browser.close();
    cleanup();
    if (r.status) process.exit(1);
    console.log(`звук: ${out}`);
    return;
  }

  const ffArgs = ['-y', '-hide_banner', '-loglevel', 'error',
    '-f', 'image2pipe', '-framerate', String(fps), '-i', '-', ...aIn, ...aArgs];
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
  cleanup();
  console.log(`\rготово: ${out}  ${scene.width}x${scene.height}  ${duration}s @ ${fps}fps  ` +
    `(${total} кадъра за ${((Date.now() - t0) / 1000).toFixed(0)}s, ${(fs.statSync(out).size / 1e6).toFixed(1)} MB)`);
})();
