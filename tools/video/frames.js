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
 * в mp4-ката. window.VO добавя глас зад кадър (voice.py) — вж. mixVoice.
 *
 * Употреба:
 *   node frames.js <сцена.html> <изход.mp4>          пълното видео
 *   node frames.js <сцена.html> <изход.png> --still 1.2   един кадър (за преглед)
 *   ... --no-audio                                    без звук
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
const noAudio = args.includes('--no-audio') && args.splice(args.indexOf('--no-audio'), 1);
const [scenePath, out] = args;
if (!scenePath || !out) {
  console.error('употреба: frames.js <сцена.html> <изход.mp4|png> [--still <сек>] [--no-audio]');
  process.exit(1);
}
if (!fs.existsSync(FF)) { console.error(`няма ffmpeg — пусни ${__dirname}/setup.sh`); process.exit(1); }

/**
 * window.VO = { voice, speed, lines: [{ t, d, say }], gain?, bed? } — narration. Each line is
 * rendered by voice.py and laid in at its `t`; the SFX bed is ducked under it
 * (sidechain, and `bed` × lower overall: the synth bed is as loud as the
 * voice before ducking) and the mix is normalised to -14 LUFS, YouTube's playback level.
 *
 * `d` is the line's length as the scene expects it — captions and cuts are
 * timed from it, so a line that came out longer than its slot is an error,
 * not a silent overlap.
 */
function mixVoice(vo, wav, duration) {
  const { execFileSync } = require('child_process');
  const dir = fs.mkdtempSync(path.join(require('os').tmpdir(), 'vo-'));
  const durs = JSON.parse(execFileSync('python3', [path.join(__dirname, 'voice.py'), dir, vo.voice, String(vo.speed),
    ...vo.lines.map(l => l.say)], { stdio: ['ignore', 'pipe', 'ignore'] }).toString());
  vo.lines.forEach((l, i) => {
    const next = i + 1 < vo.lines.length ? vo.lines[i + 1].t : duration;
    const off = Math.abs(durs[i] - l.d) > .12;
    if (off || l.t + durs[i] > next) {
      console.error(`глас: ред ${i} „${l.say}“ е ${durs[i]}s (сцената очаква ${l.d}s, слот ${(next - l.t).toFixed(2)}s)`);
      if (l.t + durs[i] > next) process.exit(1);
    }
  });
  const ins = [], fc = [];
  vo.lines.forEach((l, i) => {
    ins.push('-i', path.join(dir, `line${i}.wav`));
    const ms = Math.round(l.t * 1000);
    fc.push(`[${i + 1}:a]aresample=44100,aformat=channel_layouts=stereo,adelay=${ms}|${ms}[l${i}]`);
  });
  fc.push(`${vo.lines.map((_, i) => `[l${i}]`).join('')}amix=inputs=${vo.lines.length}:normalize=0,volume=${vo.gain || 1.8},apad[vo]`,
    '[vo]asplit[voa][vok]',
    `[0:a]volume=${vo.bed || .6}[sfx]`,
    '[sfx][vok]sidechaincompress=threshold=0.02:ratio=8:attack=8:release=300[bed]',
    `[bed][voa]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,atrim=0:${duration}[a]`);
  const mixed = wav.replace(/\.wav$/, '.mix.wav');
  execFileSync(FF, ['-y', '-hide_banner', '-loglevel', 'error', '-i', wav, ...ins,
    '-filter_complex', fc.join(';'), '-map', '[a]', '-ar', '44100', mixed]);
  fs.renameSync(mixed, wav);
  fs.rmSync(dir, { recursive: true });
  console.log(`глас: ${vo.lines.length} реда (${durs.map(d => d.toFixed(2)).join(', ')} s)`);
}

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
  const vo = await page.evaluate(() => window.VO || null);
  if ((sfx || vo) && !noAudio) {
    wav = out.replace(/\.mp4$/, '') + '.wav';
    fs.writeFileSync(wav, synth(sfx || [], duration));
    if (vo) mixVoice(vo, wav, duration);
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
