// Refuses a film that is not what the brief asks for. Reads the finished file
// and the reports the other steps wrote; changes nothing.
//
//   node unaware-hook-01/check.mjs
import { existsSync, readFileSync, statSync } from 'node:fs';
import { CAPTIONS, CLIPS, END_CARD, FPS, H, VOICE, W, caption, timeline, voiceScript } from './edit.mjs';
import { ffmpegLog, ffprobe, loudness, paths } from './lib/env.mjs';
import { loadTake } from './lib/take.mjs';

const tl = timeline();
const failures = [];
const lines = [];
const ok = (cond, pass, fail) => { if (cond) lines.push(`  ok    ${pass}`); else { lines.push(`  FAIL  ${fail}`); failures.push(fail); } };

// ── What is written on screen: the brief's lines, exactly, and nothing else.
CLIPS.forEach((clip, i) => {
  const text = caption(clip).map((w) => w.text).join(' ');
  ok(text === CAPTIONS[i], `caption ${i + 1}: "${text}"`, `caption ${i + 1} reads "${text}", the brief says "${CAPTIONS[i]}"`);
});
if (existsSync(paths.overlayReport)) {
  const drawn = JSON.parse(readFileSync(paths.overlayReport, 'utf8'));
  drawn.captions.forEach((c, i) => {
    const text = c.text.join(' ');
    ok(text === CAPTIONS[i], `drawn caption ${i + 1} is that line, at ${c.fontSize} px`, `the page drew "${text}" for caption ${i + 1}`);
  });
  const card = drawn.endCard;
  ok(card.url === END_CARD.url && card.frameworks === END_CARD.frameworks && card.wordmark === END_CARD.wordmark.join(' '),
    `end card: "${card.wordmark}", "${card.url}", "${card.frameworks}"`,
    `the end card reads "${card.wordmark}" / "${card.url}" / "${card.frameworks}"`);
  const e = drawn.extent;
  const l = drawn.limits;
  ok(e.top >= l.top && e.bottom <= l.bottom && e.left >= l.left && e.right <= l.right,
    `type and logo stay within x ${e.left}–${e.right}, y ${e.top}–${e.bottom} (allowed x ${l.left}–${l.right}, y ${l.top}–${l.bottom})`,
    `type or logo reaches x ${e.left}–${e.right}, y ${e.top}–${e.bottom}; allowed is x ${l.left}–${l.right}, y ${l.top}–${l.bottom}`);
} else {
  ok(false, '', 'overlay.json is missing — run overlay.mjs');
}

// ── The file.
if (!existsSync(paths.film)) {
  ok(false, '', `${paths.film} is missing — run the build`);
} else {
  const probe = ffprobe(paths.film);
  const v = probe.streams.find((s) => s.codec_type === 'video');
  const a = probe.streams.find((s) => s.codec_type === 'audio');
  const seconds = Number(probe.format.duration);
  ok(v?.codec_name === 'h264' && v.pix_fmt === 'yuv420p', 'video is H.264, yuv420p', `video is ${v?.codec_name} ${v?.pix_fmt}`);
  ok(v?.width === W && v?.height === H, `${W} × ${H}`, `the picture is ${v?.width} × ${v?.height}`);
  ok(v?.r_frame_rate === `${FPS}/1` && v?.avg_frame_rate === `${FPS}/1`, `${FPS} fps`, `the frame rate is ${v?.r_frame_rate} (average ${v?.avg_frame_rate})`);
  ok(Number(v?.nb_read_frames) === tl.frames, `${tl.frames} frames`, `${v?.nb_read_frames} frames, the edit has ${tl.frames}`);
  ok(seconds >= 15 && seconds <= 16, `${seconds.toFixed(3)} s (15–16 s)`, `the film is ${seconds.toFixed(3)} s; the brief asks for 15–16 s`);
  ok(a?.codec_name === 'aac' && Number(a.sample_rate) === 48000 && a.channels === 2, 'audio is AAC, 48 kHz stereo', `audio is ${a?.codec_name} ${a?.sample_rate} Hz ${a?.channels} ch`);
  const loud = loudness(paths.film);
  ok(Math.abs(loud.lufs + 14) <= 0.7, `${loud.lufs.toFixed(1)} LUFS integrated`, `loudness is ${loud.lufs.toFixed(1)} LUFS, the target is -14`);
  ok(loud.peak <= -1, `true peak ${loud.peak.toFixed(1)} dBFS`, `true peak is ${loud.peak.toFixed(1)} dBFS, over -1`);
  // The loop: the last frame against the first.
  const log = ffmpegLog(['-i', paths.film, '-filter_complex',
    `[0:v]split[a][b];[a]select='eq(n\\,0)',setpts=0[f];[b]select='eq(n\\,${tl.frames - 1})',setpts=0[l];[f][l]ssim`, '-f', 'null', '-']);
  const ssim = Number(/All:([\d.]+)/.exec(log)?.[1]);
  ok(ssim >= 0.97, `the last frame is the first (SSIM ${ssim.toFixed(3)}): the loop has no seam`, `the last frame differs from the first (SSIM ${ssim}): the loop will jump`);
  ok(existsSync(paths.cover), 'cover written', 'the cover is missing');
  ok(existsSync(paths.sheet), 'contact sheet written', 'the contact sheet is missing — run sheet.mjs');
}

// ── What is said: the take read the caption lines and the address, in that
// order, and nothing else.
const take = loadTake();
const lines4 = [...CAPTIONS, END_CARD.url];
if (take) {
  const sent = voiceScript().map((w) => w.say).join(' ');
  ok(take.text === sent, `the voice was sent the captions and the address: "${take.text}"`, `the take read "${take.text}"; the captions and the address are "${sent}" — make a new take`);
  lines4.forEach((line, i) => {
    const words = take.words.filter((w) => w.line === i).map((w) => w.word).join(' ');
    ok(words === line, `spoken line ${i + 1} is "${line}"`, `spoken line ${i + 1} is "${words}", not "${line}"`);
  });
  ok(take.voiceId === VOICE.voiceId && take.model === VOICE.model, `voice: ${take.voiceName}, ${take.service} ${take.model}`, `the take is ${take.voiceName} / ${take.model}, the edit names ${VOICE.voiceName} / ${VOICE.model}`);
  for (const s of tl.voice) lines.push(`  note  ${s.says[0].toFixed(2)}–${s.says[1].toFixed(2)} s  "${s.text}"`);
} else {
  ok(false, '', 'the voice take is missing — run voice.mjs');
}

// ── The sound.
if (existsSync(paths.audioReport)) {
  const audio = JSON.parse(readFileSync(paths.audioReport, 'utf8'));
  // A hit is heard as one when it is louder than what leads into it and than
  // the film's ordinary beat.
  for (const h of audio.hits) {
    ok(h.overLeadInDb >= 1 && h.overBeatDb >= 3,
      `a hit on frame ${h.frame}: ${h.overLeadInDb} dB over its lead-in, ${h.overBeatDb} dB over an ordinary beat`,
      `the hit on frame ${h.frame} does not stand out: ${h.overLeadInDb} dB over its lead-in, ${h.overBeatDb} dB over an ordinary beat`);
  }
  // The voice has to be followed without effort: 6 dB over everything else in
  // every sentence, and over it by 3 dB even in its hardest word.
  for (const s of audio.voice.spoken) {
    ok(s.overRestDb >= 6, `"${s.text}" is ${s.overRestDb} dB over the music and effects`, `"${s.text}" is only ${s.overRestDb} dB over the music and effects`);
  }
  const worst = audio.voice.hardestWords[0];
  ok(worst.overRestDb >= 3, `the hardest word to hear, "${worst.word}", is ${worst.overRestDb} dB over the music and effects`, `"${worst.word}" is only ${worst.overRestDb} dB over the music and effects`);
  for (const c of audio.clips) lines.push(`  note  ${c.clip}: its own sound is ${c.kept ? 'kept' : 'muted'} — ${c.why}`);
} else {
  ok(false, '', 'audio.json is missing — run audio.mjs');
}

// ── The raw clips: under 50 MB they are committed, over it they are listed in the PR.
CLIPS.forEach((clip, i) => {
  const file = paths.clip(i);
  if (!existsSync(file)) return;
  const mb = statSync(file).size / 1e6;
  lines.push(`  note  ${clip.file}: ${mb.toFixed(1)} MB${mb > 50 ? ' — over 50 MB: do not commit it, list it in the PR' : ''}`);
});

console.log(lines.join('\n'));
if (failures.length) { console.error(`check: ${failures.length} failed`); process.exit(1); }
console.log('check: all passed');
