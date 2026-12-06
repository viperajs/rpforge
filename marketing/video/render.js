#!/usr/bin/env node
/**
 * Renders one of the short vertical videos in this folder.
 *
 *   node render.js patrick-01            the video, its cover and its contact sheet
 *   node render.js patrick-01 --still 9.6 out.png    one frame, over the clip
 *
 * A video is a scene (scenes/<name>.html) over a clip (assets/<name>/…):
 *
 *   1. The site's stylesheet is compiled for the scene (lib/css.js), so the
 *      product on screen wears the site's own CSS.
 *   2. Chromium draws the scene frame by frame — window.render(t), then a
 *      screenshot with a transparent background — and ffmpeg lays each frame
 *      over the clip: trimmed, scaled to 1080x1920 and brought to 30 fps.
 *      Nothing runs in real time, so a render is the same on any machine.
 *   3. The sound after the cut is synthesised from the scene's cues
 *      (lib/audio.js); the clip keeps its own sound. The mix is brought to
 *      about -14 LUFS with a fixed gain and a limiter (never a compressor
 *      that would lift the quiet half of the joke).
 *   4. out/rpforge-<name>.mp4 (H.264 + AAC), a cover and a contact sheet of
 *      one frame a second.
 *
 * Needs ffmpeg with libx264 and aac on PATH (FFMPEG / FFPROBE override),
 * Playwright with its Chromium, `npm ci` in frontend-react (step 1) and
 * `npm install` here (the fonts).
 */
const { spawn, spawnSync } = require('child_process');
const fs = require('fs');
const path = require('path');
const { buildSiteCss } = require('./lib/css');
const { synth } = require('./lib/audio');

const FF = process.env.FFMPEG || 'ffmpeg';
const FFPROBE = process.env.FFPROBE || 'ffprobe';
const TARGET_LUFS = -14;
const W = 1080, H = 1920;
// Where the apps draw their own interface over a video: nothing of ours goes there.
const SAFE_TOP = 220, SAFE_BOTTOM = 380;

const args = process.argv.slice(2);
const stillAt = args.includes('--still') ? args.splice(args.indexOf('--still'), 3).slice(1) : null;
const name = args[0];
if (!name) { console.error('usage: node render.js <scene> [--still <seconds> <out.png>]'); process.exit(1); }

const ROOT = __dirname;
const scenePath = path.join(ROOT, 'scenes', `${name}.html`);
const outDir = path.join(ROOT, 'out');
const tmp = path.join(ROOT, '.cache', name);
const out = (suffix) => path.join(outDir, `rpforge-${name}${suffix}`);

function ff(argv, { capture = false } = {}) {
  const run = spawnSync(FF, ['-hide_banner', '-y', ...argv], { encoding: 'utf8', maxBuffer: 64 << 20 });
  if (run.status !== 0) throw new Error(`ffmpeg ${argv.join(' ')}\n${run.stderr}`);
  return capture ? run.stderr : '';
}

/** Integrated loudness (LUFS) and true peak (dBTP) of a file, by EBU R128. */
function loudness(file) {
  const log = ff(['-i', file, '-af', 'ebur128=peak=true', '-f', 'null', '-'], { capture: true });
  const summary = log.slice(log.lastIndexOf('Summary:'));
  return { lufs: Number(/I:\s+(-?[\d.]+) LUFS/.exec(summary)[1]), peak: Number(/Peak:\s+(-?[\d.]+) dBFS/.exec(summary)[1]) };
}

// The clip → RGB at 1080x1920, 30 fps. It carries no colour tags; at 720p it is BT.709.
const toStage = (label, start, end, frames) =>
  `trim=start=${start}:end=${end},setpts=PTS-STARTPTS,fps=30,`
  + `scale=${W}:${H}:flags=lanczos+accurate_rnd+full_chroma_int:in_color_matrix=bt709:in_range=tv,format=gbrp,`
  // Upscaled 1.5x: a light sharpen on luma brings back the edges Lanczos softens.
  + `unsharp=5:5:0.3,tpad=stop_mode=clone:stop=4,trim=end_frame=${frames},setpts=PTS-STARTPTS,setsar=1[${label}]`;

(async () => {
  const { chromium } = require('playwright');
  fs.mkdirSync(outDir, { recursive: true });
  fs.mkdirSync(tmp, { recursive: true });
  buildSiteCss();

  const browser = await chromium.launch({ args: ['--allow-file-access-from-files'] });
  // A phone: the site's phone layout and its touch sizes. 540x960 at scale 2 is 1080x1920.
  const context = await browser.newContext({ viewport: { width: W / 2, height: H / 2 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
  const page = await context.newPage();
  page.on('pageerror', (e) => { console.error('scene error:', e.message); process.exit(1); });
  await page.goto('file://' + scenePath, { waitUntil: 'load' });
  // Fonts load lazily, only once something visible uses them: load them all
  // now or later frames come out in the fallback face.
  await page.evaluate(() => Promise.all([...document.fonts].map((f) => f.load())));
  await page.evaluate(() => document.fonts.ready);
  const scene = await page.evaluate(() => window.SCENE);
  const cues = await page.evaluate(() => window.CUES || []);
  const clip = path.resolve(path.dirname(scenePath), scene.clip.file);
  if (!fs.existsSync(clip)) { console.error(`missing clip: ${path.relative(ROOT, clip)}`); process.exit(1); }
  const { parts, fps, frames } = scene;
  const frame = async (t) => { await page.evaluate((s) => window.render(s), t); return page.screenshot({ type: 'png', omitBackground: true }); };
  // What the scene has drawn in the frame it is showing: the highest and the
  // lowest edge of anything visible (device px), full-frame layers aside and
  // each element cut to the boxes that clip it.
  const drawn = () => page.evaluate((scale) => {
    let top = Infinity, bottom = -Infinity, topOf = '', bottomOf = '';
    const label = (el) => el.id ? '#' + el.id : el.tagName.toLowerCase() + (el.classList[0] ? '.' + el.classList[0] : '');
    for (const el of document.querySelectorAll('#stage *')) {
      if (el.classList.contains('layer') || el.closest('svg') && el.tagName !== 'svg') continue;
      // Only what paints: text, a picture, a background or a border. A box that only holds others draws nothing.
      const own = getComputedStyle(el);
      const clear = (c) => c === 'transparent' || /,\s*0\)$/.test(c);
      const paints = /^(img|svg)$/i.test(el.tagName) || [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())
        || !clear(own.backgroundColor) || own.backgroundImage !== 'none'
        || ['Top', 'Right', 'Bottom', 'Left'].some((side) => parseFloat(own[`border${side}Width`]) > 0 && !clear(own[`border${side}Color`]));
      if (!paints) continue;
      let r = el.getBoundingClientRect(), a = r.top, b = r.bottom, alpha = 1, shown = r.width > 0 && r.height > 0;
      for (let n = el; shown && n && n.id !== 'stage'; n = n.parentElement) {
        const cs = getComputedStyle(n);
        if (cs.display === 'none' || cs.visibility === 'hidden') shown = false;
        alpha *= Number(cs.opacity);
        if (n !== el && cs.overflow !== 'visible') { const c = n.getBoundingClientRect(); a = Math.max(a, c.top); b = Math.min(b, c.bottom); }
      }
      if (!shown || alpha < 0.03 || b <= a) continue;
      if (a < top) { top = a; topOf = label(el); }
      if (b > bottom) { bottom = b; bottomOf = label(el); }
    }
    return { top: top * scale, bottom: bottom * scale, topOf, bottomOf };
  }, scene.scale);

  // The picture under the overlay: the clip, black under the opaque product
  // section, then the clip's trimmed head for the loop.
  const graph = [
    `[0:v]split=2[a0][c0]`,
    `[a0]${toStage('va', scene.clip.in, scene.clip.out, parts.clip)}`,
    `[c0]${toStage('vc', 0, scene.clip.in, parts.loop)}`,
    `color=c=black:s=${W}x${H}:r=${fps},format=gbrp,trim=end_frame=${parts.ui + parts.end},setsar=1[vb]`,
    `[va][vb][vc]concat=n=3:v=1:a=0[base]`,
    `[1:v]format=gbrap[ov]`,
    `[base][ov]overlay=format=gbrp:shortest=1,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[v]`,
  ].join(';');

  if (stillAt) {
    const [at, file] = stillAt;
    const png = path.join(tmp, 'still-overlay.png');
    fs.writeFileSync(png, await frame(Number(at)));
    await browser.close();
    const n = Math.round(Number(at) * fps);
    ff(['-i', clip, '-loop', '1', '-framerate', String(fps), '-i', png, '-filter_complex',
      graph.replace('shortest=1', 'shortest=0') + `;[v]select=eq(n\\,${n})[one]`, '-map', '[one]', '-frames:v', '1', '-update', '1', path.resolve(file)]);
    console.log(`still: ${file} (t=${at}s)`);
    return;
  }

  // ── picture ──────────────────────────────────────────────────────────────
  const silent = path.join(tmp, 'picture.mp4');
  const enc = spawn(FF, ['-hide_banner', '-loglevel', 'error', '-y', '-i', clip,
    '-f', 'image2pipe', '-framerate', String(fps), '-c:v', 'png', '-i', '-',
    '-filter_complex', graph, '-map', '[v]',
    '-c:v', 'libx264', '-preset', 'slow', '-crf', '16', '-profile:v', 'high', '-pix_fmt', 'yuv420p', '-r', String(fps),
    '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-color_range', 'tv', silent],
  { stdio: ['pipe', 'inherit', 'inherit'] });
  const encoded = new Promise((res, rej) => enc.on('close', (c) => (c ? rej(new Error('ffmpeg exited ' + c)) : res())));
  const t0 = Date.now();
  const edge = { top: Infinity, bottom: -Infinity };
  for (let i = 0; i < frames; i++) {
    const png = await frame(i / fps);
    const box = await drawn();
    if (box.top < edge.top) Object.assign(edge, { top: box.top, topOf: box.topOf, topAt: i });
    if (box.bottom > edge.bottom) Object.assign(edge, { bottom: box.bottom, bottomOf: box.bottomOf, bottomAt: i });
    if (!enc.stdin.write(png)) await new Promise((r) => enc.stdin.once('drain', r));
    if (i % fps === 0) process.stdout.write(`\rframe ${i}/${frames}`);
  }
  enc.stdin.end();
  await encoded;
  await browser.close();
  process.stdout.write(`\r${frames} frames in ${((Date.now() - t0) / 1000).toFixed(0)}s\n`);
  const safe = `drawn between y=${edge.top.toFixed(0)} (${edge.topOf}, frame ${edge.topAt}) and y=${edge.bottom.toFixed(0)} (${edge.bottomOf}, frame ${edge.bottomAt})`
    + ` of ${H}; safe is ${SAFE_TOP}..${H - SAFE_BOTTOM}`;
  if (edge.top < SAFE_TOP - 0.5 || edge.bottom > H - SAFE_BOTTOM + 0.5) throw new Error('outside the safe zones: ' + safe);
  console.log(safe);

  // ── sound ────────────────────────────────────────────────────────────────
  const total = frames / fps;
  const cut = parts.clip / fps, loopAt = (frames - parts.loop) / fps;
  const synthWav = path.join(tmp, 'synth.wav');
  fs.writeFileSync(synthWav, synth(cues, total));
  // The clip's own sound, cleaned once so the head that closes the loop and
  // the body that opens it are one continuous recording: rumble out, a little
  // of the hiss down, level up. "Patrick…" peaks are held by the limiter at the end.
  const clipWav = path.join(tmp, 'clip.wav');
  ff(['-i', clip, '-vn', '-af', 'aresample=48000,highpass=f=70,afftdn=nr=6:nf=-48,volume=9dB', '-c:a', 'pcm_f32le', clipWav]);
  const premix = path.join(tmp, 'premix.wav');
  const mixGraph = [
    `[0:a]asplit=2[b0][h0]`,
    `[b0]atrim=start=${scene.clip.in}:end=${scene.clip.out},asetpts=PTS-STARTPTS,afade=t=out:st=${(cut - 0.012).toFixed(4)}:d=0.012[body]`,
    `[h0]atrim=start=0:end=${scene.clip.in},asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.1,adelay=${Math.round(loopAt * 1000)}:all=1[head]`,
  ];
  // A voice line (scene.voice: { file, at, tempo }) sits on top of the
  // synthesised sound, which ducks under it. A scene may name one before its
  // file exists: the render then says so and goes on without it.
  const voice = scene.voice && path.resolve(path.dirname(scenePath), scene.voice.file);
  const hasVoice = !!voice && fs.existsSync(voice);
  if (voice && !hasVoice) console.warn(`NO VOICE: ${path.relative(ROOT, voice)} is missing, rendering without it`);
  if (hasVoice) {
    mixGraph.push(
      `[2:a]aresample=48000,aformat=channel_layouts=stereo,highpass=f=80,atempo=${scene.voice.tempo || 1},volume=${scene.voice.gain || 0}dB,`
        // Padded to length by sample count: after atempo, adelay leaves the timestamps
        // where they were, and a trim by time then cut the delay off (the line played at 0 s).
        + `adelay=${Math.round(scene.voice.at * 1000)}:all=1,apad=whole_dur=${total},asplit=2[vo][key]`,
      `[1:a][key]sidechaincompress=threshold=0.015:ratio=8:attack=5:release=400:makeup=1[bed]`,
      `[body][head][bed][vo]amix=inputs=4:normalize=0:duration=longest,apad,atrim=end=${total}[m]`);
  } else {
    mixGraph.push(`[body][head][1:a]amix=inputs=3:normalize=0:duration=longest,apad,atrim=end=${total}[m]`);
  }
  ff(['-i', clipWav, '-i', synthWav, ...(hasVoice ? ['-i', voice] : []), '-filter_complex', mixGraph.join(';'), '-map', '[m]', '-c:a', 'pcm_f32le', premix]);
  // One fixed gain to the target, then a limiter for the peaks; measured again
  // because the limiter takes a little off.
  const master = path.join(tmp, 'master.wav');
  let gain = TARGET_LUFS - loudness(premix).lufs, final = null;
  for (let pass = 0; pass < 4; pass++) {
    ff(['-i', premix, '-af', `volume=${gain.toFixed(2)}dB,alimiter=limit=0.84:attack=3:release=60:level=disabled`, '-ar', '48000', '-c:a', 'pcm_s24le', master]);
    final = loudness(master);
    if (Math.abs(final.lufs - TARGET_LUFS) <= 0.25) break;
    gain += TARGET_LUFS - final.lufs;
  }

  // ── out ──────────────────────────────────────────────────────────────────
  const mp4 = out('.mp4');
  ff(['-i', silent, '-i', master, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000',
    '-t', String(total), '-movflags', '+faststart', mp4]);
  ff(['-ss', String(scene.cover), '-i', mp4, '-frames:v', '1', '-q:v', '2', '-update', '1', out('-cover.jpg')]);
  // The frame at every whole second and the last one (which runs into the
  // first), each stamped with its time and with the safe zones' edges drawn in.
  const shots = Math.ceil(frames / fps) + ((frames - 1) % fps ? 1 : 0);
  const cols = Math.ceil(shots / 2);
  const k = 360 / W;
  ff(['-i', mp4, '-vf', `select='not(mod(n\\,${fps}))+eq(n\\,${frames - 1})',scale=360:640,`
    + `drawbox=x=0:y=${Math.round(SAFE_TOP * k)}:w=iw:h=1:color=cyan@0.7:t=fill,drawbox=x=0:y=${Math.round((H - SAFE_BOTTOM) * k)}:w=iw:h=1:color=cyan@0.7:t=fill,`
    + `drawtext=text='%{pts\\:hms}':x=12:y=h-34:fontsize=22:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=6,tile=${cols}x2:padding=6:color=0x111111`,
    '-fps_mode', 'vfr', '-frames:v', '1', '-q:v', '3', '-update', '1', out('-contact.jpg')]);

  const probe = spawnSync(FFPROBE, ['-v', 'error', '-show_entries', 'stream=codec_name,width,height,r_frame_rate,nb_frames,sample_rate:format=duration,size', '-of', 'default=nw=1', mp4], { encoding: 'utf8' }).stdout;
  const mixed = loudness(mp4);
  console.log(probe.trim().split('\n').join('  '));
  console.log(`loudness: ${mixed.lufs} LUFS integrated, true peak ${mixed.peak} dBTP (master before AAC: ${final.lufs} LUFS)`);
  console.log(`wrote ${path.relative(process.cwd(), mp4)}, ${path.basename(out('-cover.jpg'))}, ${path.basename(out('-contact.jpg'))}`);
})().catch((e) => { console.error(e.message || e); process.exit(1); });
